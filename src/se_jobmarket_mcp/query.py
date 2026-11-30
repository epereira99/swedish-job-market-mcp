"""All SQL the MCP server runs (CLAUDE.md §9 rule 7), over the served DuckDB file.

This is the layer to swap for BigQuery later: callers pass ids and dates and get plain Python values back.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import duckdb

GRANULARITIES = ("month", "quarter", "year")
SENIORITY_LEVELS = ("student", "junior", "mid", "senior", "unknown")


def connect(path: Path) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(path), read_only=True)


def meta(con: duckdb.DuckDBPyConnection) -> dict:
    cursor = con.execute("select * from meta")
    return dict(zip([c[0] for c in cursor.description], cursor.fetchall()[0], strict=True))


@dataclass(frozen=True)
class Filters:
    """Resolved filters: ids, never free text."""

    region: str | None = None  # county code, "01"
    occupation: str | None = None  # an occupation or occupation-group concept id
    employers: tuple[str, ...] = ()  # exact employer names
    industry: str | None = None  # 2-digit SNI division
    seniority: str | None = None


def _where(start: date, end: date, f: Filters) -> tuple[str, dict]:
    clauses, params = ["month between $start and $end"], {"start": start, "end": end}
    if f.region:
        clauses.append("list_contains(region_codes, $region)")  # an ad reposted in several counties counts in each
        params["region"] = f.region
    if f.occupation:
        clauses.append("(occupation_id = $occupation or occupation_group_id = $occupation)")
        params["occupation"] = f.occupation
    if f.employers:
        clauses.append("list_contains($employers, employer_name)")
        params["employers"] = list(f.employers)
    if f.industry:
        clauses.append("industry_sni = $industry")
        params["industry"] = f.industry
    if f.seniority:
        clauses.append("seniority = $seniority")
        params["seniority"] = f.seniority
    return " and ".join(clauses), params


def _series_params(series: dict[str, list[str]]) -> dict:
    """A series is a skill ({"python": ["python"]}) or a category ({"llm": [its skills]}): one (key, skill) row each."""
    pairs = [(key, skill) for key, skills in series.items() for skill in skills]
    return {"pair_keys": [k for k, _ in pairs], "pair_skills": [s for _, s in pairs]}


_SERIES = "series as (select unnest($pair_keys) key, unnest($pair_skills) skill_id)"


def trends(
    con: duckdb.DuckDBPyConnection,
    series: dict[str, list[str]],
    start: date,
    end: date,
    granularity: str,
    f: Filters,
) -> list[tuple[date, str, int, int]]:
    """(period start, series key, ads_with_skill, total_ads) for every period in [start, end], empty periods
    included. An ad counts once per series, however many of the series' skills it names."""
    where, params = _where(start, end, f)
    sql = f"""
        with f as (select ad_id, date_trunc($granularity, month)::date period from ads where {where}),
        {_SERIES},
        periods as (
            select distinct date_trunc($granularity, m)::date period
            from range($start::timestamp, $end::timestamp + interval 1 month, interval 1 month) t(m)),
        totals as (select period, count(*) total_ads from f group by 1),
        hits as (
            select f.period, k.key, count(distinct f.ad_id) n
            from f join ad_skills s using (ad_id) join series k using (skill_id) group by all)
        select p.period, k.key, coalesce(h.n, 0)::int, coalesce(t.total_ads, 0)::int
        from periods p cross join (select unnest($keys) key) k
        left join totals t using (period) left join hits h using (period, key)
        order by 1, list_position($keys, k.key)"""
    keys = {"keys": list(series), "granularity": granularity}
    return con.execute(sql, {**params, **_series_params(series), **keys}).fetchall()


def layer_counts(
    con: duckdb.DuckDBPyConnection, series: dict[str, list[str]], start: date, end: date, f: Filters
) -> dict[str, dict[str, int]]:
    """Per series, over the whole range: ads where JobTech's tags found it, where the dictionary did, and either."""
    where, params = _where(start, end, f)
    sql = f"""
        with {_SERIES}
        select k.key, count(distinct ad_id) filter (where layer = 1),
               count(distinct ad_id) filter (where layer = 2), count(distinct ad_id)
        from (select ad_id from ads where {where}) a join ad_skills s using (ad_id) join series k using (skill_id)
        group by 1"""
    rows = con.execute(sql, {**params, **_series_params(series)}).fetchall()
    found = {r[0]: {"jobtech_tags": r[1], "dictionary": r[2], "either": r[3]} for r in rows}
    return {k: found.get(k, {"jobtech_tags": 0, "dictionary": 0, "either": 0}) for k in series}


def unknown_seniority_share(con: duckdb.DuckDBPyConnection, start: date, end: date, f: Filters) -> float | None:
    """Share of the ads matching `f` (seniority aside) whose seniority is unknown."""
    where, params = _where(start, end, Filters(f.region, f.occupation, f.employers, f.industry))
    return con.execute(f"select avg((seniority = 'unknown')::int) from ads where {where}", params).fetchall()[0][0]


def skills(con: duckdb.DuckDBPyConnection) -> list[tuple[str, str, str, list[str], int]]:
    """(skill_id, name, category, aliases, ads)."""
    return con.sql("""
        select k.skill_id, k.name, k.category, k.aliases, coalesce(n, 0)::int
        from skills k left join (select skill_id, count(distinct ad_id) n from ad_skills group by 1) using (skill_id)
        order by k.name""").fetchall()


def categories(con: duckdb.DuckDBPyConnection) -> list[tuple[str, list[str], list[str], int]]:
    """(category, its skill ids, their names, ads naming any of them)."""
    return con.sql("""
        select k.category, list(distinct k.skill_id order by k.skill_id), list(distinct k.name order by k.name),
               count(distinct s.ad_id)::int
        from skills k left join ad_skills s using (skill_id) group by 1 order by 4 desc, 1""").fetchall()


def seniority_levels(con: duckdb.DuckDBPyConnection) -> list[tuple[str, int]]:
    """(level, ads)."""
    return con.sql("select seniority, count(*)::int from ads group by 1 order by 2 desc").fetchall()


def regions(con: duckdb.DuckDBPyConnection) -> list[tuple[str, str, int]]:
    """(county code, name, ads)."""
    return con.sql("""
        select r.region_code, r.name, coalesce(n, 0)::int from regions r
        left join (select unnest(region_codes) region_code, count(*) n from ads group by 1) using (region_code)
        order by 1""").fetchall()


def occupations(con: duckdb.DuckDBPyConnection) -> list[tuple[str, str, str, str | None, int]]:
    """(concept id, name, 'occupation_group' | 'occupation', the group's SSYK code or the occupation's group, ads)."""
    return con.sql("""
        select g.group_id, g.name, 'occupation_group', g.ssyk, count(a.ad_id)::int
        from occupation_groups g left join ads a on a.occupation_group_id = g.group_id group by all
        union all
        select o.occupation_id, o.name, 'occupation', any_value(g.name), count(a.ad_id)::int
        from occupations o left join ads a using (occupation_id)
        left join occupation_groups g on g.group_id = a.occupation_group_id group by all
        order by 3 desc, 5 desc""").fetchall()


def industries(con: duckdb.DuckDBPyConnection) -> list[tuple[str, str, int]]:
    """(2-digit SNI, name, ads); only ads from 2021 on have an industry."""
    return con.sql("""
        select i.industry_sni, i.name, count(a.ad_id)::int
        from industries i left join ads a using (industry_sni) group by all order by 3 desc, 1""").fetchall()


def employers(con: duckdb.DuckDBPyConnection, text: str, limit: int) -> list[tuple[str, int]]:
    """(employer name, ads) for names containing `text`, ignoring case; most ads first."""
    return con.execute(
        """select employer_name, count(*)::int from ads where contains(lower(employer_name), lower($text))
           group by 1 order by 2 desc, 1 limit $limit""",
        {"text": text, "limit": limit},
    ).fetchall()
