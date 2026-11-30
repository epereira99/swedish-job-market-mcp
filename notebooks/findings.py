"""Helpers for findings.ipynb: the comparison rules, on top of the server's own queries.

Every share comes from `query.trends` / `query.layer_counts`, so the notebook and the MCP tool give the same numbers.
"""

from dataclasses import dataclass
from datetime import date
from math import sqrt

import duckdb

from se_jobmarket_mcp import query as db

DATA_VERSION = "2026-11-30-ce479417"
DEVELOPERS_SSYK = "2512"
MIN_ADS = 30

Count = tuple[int, int]  # (ads with the skill, all ads)
Series = dict[str, list[str]]


def wilson(hits: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson interval for a share."""
    p, d = hits / total, 1 + z * z / total
    middle = (p + z * z / (2 * total)) / d
    half = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / d
    return middle - half, middle + half


def direction(a: Count, b: Count) -> int:
    """+1 / -1 if b's share is clearly above / below a's (intervals apart), else 0; 0 under MIN_ADS ads."""
    if min(a[1], b[1]) < MIN_ADS:
        return 0
    (a_low, a_high), (b_low, b_high) = wilson(*a), wilson(*b)
    return (b_low > a_high) - (b_high < a_low)


def counts(con, series: Series, years: range, f: db.Filters = db.Filters()) -> dict[str, Count]:  # noqa: B008 (frozen)
    """Per series, January-September of `years` pooled."""
    pooled = {key: (0, 0) for key in series}
    for year in years:
        for _, key, hits, total in db.trends(con, series, date(year, 1, 1), date(year, 9, 1), "year", f):
            pooled[key] = (pooled[key][0] + hits, pooled[key][1] + total)
    return pooled


def minus(a: Count, b: Count) -> Count:
    return a[0] - b[0], a[1] - b[1]


@dataclass(frozen=True)
class Group:
    """One side of a comparison."""

    years: range
    region: str | None = None

    def counts(self, con, series: Series, **filters) -> dict[str, Count]:
        return counts(con, series, self.years, db.Filters(region=self.region, **filters))


def top_employer(con: duckdb.DuckDBPyConnection, skills: list[str], groups: tuple[Group, Group]) -> str | None:
    """The employer with the most ads naming any of `skills` in the two groups together."""
    in_group = " or ".join(
        "(year(month) between ? and ? and month(month) <= 9 and (? is null or list_contains(region_codes, ?)))"
        for _ in groups
    )
    params = [p for g in groups for p in (g.years[0], g.years[-1], g.region, g.region)]
    rows = con.execute(
        f"""select employer_name, count(distinct ad_id) n from ads join ad_skills using (ad_id)
            where list_contains(?, skill_id) and employer_name is not null and ({in_group})
            group by 1 order by n desc, 1 limit 1""",
        [skills, *params],
    ).fetchall()
    return rows[0][0] if rows else None


def top_junior_employer(con: duckdb.DuckDBPyConnection, groups: tuple[Group, Group]) -> str:
    """The employer with the most junior ads, January-September of the two groups' years."""
    return con.execute(
        """select employer_name from ads
           where seniority = 'junior' and employer_name is not null and month(month) <= 9
                 and (year(month) between ? and ? or year(month) between ? and ?)
           group by 1 order by count(*) desc, 1 limit 1""",
        [y for g in groups for y in (g.years[0], g.years[-1])],
    ).fetchall()[0][0]


def junior_outside(con: duckdb.DuckDBPyConnection, sni: str, years: range) -> dict[int, Count]:
    """Per year: (junior, known seniority) ads of employers whose industry is known and is not `sni`."""
    rows = con.execute(
        """select year(month), count_if(seniority = 'junior'), count_if(seniority in ('junior', 'mid', 'senior'))
           from ads where industry_sni <> ? and month(month) <= 9 and year(month) between ? and ?
           group by 1 order by 1""",
        [sni, years[0], years[-1]],
    ).fetchall()
    return {year: (hits, known) for year, hits, known in rows}


def skills_per_ad(con: duckdb.DuckDBPyConnection, years: range) -> float:
    """Mean number of distinct skills per ad, January-September of `years`."""
    return con.execute(
        """select count(distinct (s.ad_id, s.skill_id)) filter (where s.ad_id is not null) / count(distinct a.ad_id)
           from ads a left join ad_skills s using (ad_id)
           where year(month) between ? and ? and month(month) <= 9""",
        [years[0], years[-1]],
    ).fetchall()[0][0]


@dataclass(frozen=True)
class Comparison:
    key: str
    a: Count
    b: Count
    employer: str | None  # the one left out in check (a)
    verdict: str  # "up", "down" or why not

    @property
    def change(self) -> float:
        """In percentage points."""
        return 100 * (self.b[0] / self.b[1] - self.a[0] / self.a[1])


def compare(con, key: str, skills: list[str], a: Group, b: Group, developers: str) -> Comparison:
    """b against a, with its two checks. `developers` is the concept id of occupation group 2512."""
    one = {key: skills}
    base = a.counts(con, one)[key], b.counts(con, one)[key]
    employer = top_employer(con, skills, (a, b))
    names = (employer,) if employer else ()
    without = [
        minus(n, g.counts(con, one, employers=names)[key]) if names else n for n, g in zip(base, (a, b), strict=True)
    ]
    devs = a.counts(con, one, occupation=developers)[key], b.counts(con, one, occupation=developers)[key]
    way = direction(*base)
    if not way:
        verdict = "unclear"
    elif direction(*without) != way:
        verdict = "not without the top employer"
    elif direction(*devs) != way:
        verdict = "not among developers"
    else:
        verdict = "up" if way > 0 else "down"
    return Comparison(key, *base, employer, verdict)
