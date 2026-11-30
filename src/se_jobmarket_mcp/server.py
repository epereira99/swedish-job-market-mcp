"""The MCP server: `skill_trends`, two helpers, the methodology resource and the `market_brief` prompt.

Read-only and deterministic: every number is SQL in `query.py` over the served DuckDB file, with no LLM calls.
Errors are written for the calling model to act on ("did you mean ...?").

Run: se-jobmarket-mcp (stdio) or se-jobmarket-mcp --http (Streamable HTTP on $PORT). Which data file: see data.py.
"""

import argparse
import os
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from se_jobmarket_mcp import config, data, hosted
from se_jobmarket_mcp import query as db
from se_jobmarket_mcp.resolve import Resolution, Resolver

SMALL_SAMPLE = 30  # decided in CLAUDE.md §5.2: warn below this many ads in a period, still return the number
FIRST_MONTH = date(config.FIRST_YEAR, 1, 1)
INDUSTRY_FROM = date(2021, 1, 1)  # ads before 2021 have no org number, so no industry (DECISIONS P1)
METHODOLOGY = Path(__file__).with_name("methodology.md")
READ_ONLY = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)

INSTRUCTIONS = """Skill demand in Swedish Data/IT job ads (Arbetsförmedlingen / JobTech, January 2016 to today).
Use skill_trends for any question about how often ads ask for a skill, over time or by county, occupation, employer,
industry or seniority. Report `share` (ads with the skill / all matching ads), not raw counts: total ad volume swings
with the economy, and the data covers ads on Platsbanken, not the whole market. For a group of skills ("LLM skills",
"cloud") pass a category, which counts each ad once; never add up single-skill shares. Quote numbers exactly as
returned, with data_as_of, and pass on the warnings. Read jobmarket://methodology before making claims about
data quality."""


def _month(value: str | None, default: date, end: bool = False) -> date:
    """'2024-03' or '2024' (January, or December when it is the end of the range)."""
    if value is None:
        return default
    try:
        parts = [int(p) for p in value.strip().split("-")]
        return date(parts[0], parts[1] if len(parts) > 1 else (12 if end else 1), 1)
    except (ValueError, IndexError) as e:
        raise ToolError(f"Month '{value}' is not YYYY-MM or YYYY, e.g. '2023-01' or '2023'.") from e


def _label(period: date, granularity: str) -> str:
    if granularity == "year":
        return str(period.year)
    if granularity == "quarter":
        return f"{period.year}-Q{(period.month - 1) // 3 + 1}"
    return period.strftime("%Y-%m")


def _some(periods: list[str], n: int = 10) -> str:
    return ", ".join(periods[:n]) + (f" and {len(periods) - n} more" if len(periods) > n else "")


def _not_found(r: Resolution, kind: str, common: list | None = None) -> str:
    if kind == "employer" and r.candidates:
        names = ", ".join(c["name"] for c in r.candidates[:5])
        return f"'{r.term}' matches too many employer names (e.g. {names}); use a longer part of the name."
    if kind == "employer":
        return f"No employer name contains '{r.term}'. Try a shorter part of the name, without 'AB'."
    message = f"Unknown {kind} '{r.term}'."
    if r.candidates:
        return message + " Did you mean: " + ", ".join(f"'{c['name']}'" for c in r.candidates[:5]) + "?"
    if common:  # nothing close: name the most common ones, so the model can pick instead of guessing again
        message += " The most common: " + "; ".join(f"{e.id} {e.name}" for e in common) + "."
    return message + f" Browse them with list_dimensions(kind='{PLURAL[kind]}')."


PLURAL = {
    "skill": "skills",
    "category": "categories",
    "region": "regions",
    "occupation": "occupations",
    "industry": "industries",
    "seniority": "seniority",
}


def _one(value, name: str):
    """A filter takes one value; a model may send a list."""
    if isinstance(value, list):
        if len(value) > 1:
            raise ToolError(
                f"One {name} per call: call skill_trends once per {name} and compare the results "
                f"(got {', '.join(map(str, value))})."
            )
        return value[0] if value else None
    return value


def create_server(db_path: Path) -> MCPServer:
    con = db.connect(db_path)
    resolver = Resolver(con)
    meta = db.meta(con)
    last_month = meta["data_as_of"].replace(day=1)
    unknown_share = db.unknown_seniority_share(con, FIRST_MONTH, last_month, db.Filters()) or 0.0
    mcp = MCPServer("swedish-job-market", instructions=INSTRUCTIONS)

    def resolved(term: str | None, kind: str) -> dict | None:
        if term is None:
            return None
        r = resolver.resolve(term, kind)
        if r.match is None:
            common = sorted(resolver.entries.get(kind, []), key=lambda e: -e.ads)[:6]
            raise ToolError(_not_found(r, kind, common))
        return r.match

    @mcp.tool(annotations=READ_ONLY)
    def skill_trends(
        skills: Annotated[
            list[str] | str | None, Field(description="Skills, any language or alias: 'k8s', 'maskininlärning'")
        ] = None,
        categories: Annotated[
            list[str] | str | None,
            Field(
                description="Skill categories, each counted as ads naming any skill in it: 'llm', 'cloud', 'ml_ai'. "
                "1-5 skills and categories in all. See list_dimensions(kind='categories')",
            ),
        ] = None,
        from_month: Annotated[str | None, Field(description="YYYY-MM or YYYY; default 2016-01")] = None,
        to_month: Annotated[str | None, Field(description="YYYY-MM or YYYY; default the latest month")] = None,
        granularity: Literal["month", "quarter", "year"] = "quarter",
        region: Annotated[
            str | list[str] | None, Field(description="One county (län) or big city: 'Stockholm', 'Göteborg'")
        ] = None,
        occupation: Annotated[
            str | list[str] | None,
            Field(description="One occupation or occupation group: 'Data scientist', 'software developers', '2512'"),
        ] = None,
        employer: Annotated[str | list[str] | None, Field(description="Part of one employer's name: 'Spotify'")] = None,
        industry: Annotated[
            str | list[str] | None,
            Field(description="One SNI division, code or name: '62', 'IT consultancies', 'staffing'; ads from 2021 on"),
        ] = None,
        seniority: Annotated[
            str | list[str] | None,
            Field(description="One level: student, junior, mid, senior or unknown; 'thesis', 'entry level' work too"),
        ] = None,
    ) -> dict[str, Any]:
        """Share of Swedish Data/IT job ads that ask for each skill or skill category, per period, with filters.

        For each period: total_ads (ads matching the filters) and, per skill or category, ads_with_skill and share
        (= ads_with_skill / total_ads). A category counts an ad once if it names any of the category's skills, so
        use it for a group ("LLM skills", "cloud"), not a sum of single skills. Compare by share. Also returns what
        each term and filter was resolved to, which extraction layer found the skill, data_as_of, and warnings
        (small samples, unknown terms, partial coverage) that should be passed on to the user.
        """
        start = max(_month(from_month, FIRST_MONTH), FIRST_MONTH)
        end = min(_month(to_month, last_month, end=True), last_month)
        if start > end:
            raise ToolError(f"from_month is after to_month; the data runs from {FIRST_MONTH:%Y-%m} to {end:%Y-%m}.")
        skills, categories = ([v] if isinstance(v, str) else v or [] for v in (skills, categories))
        region, occupation, employer, industry, seniority = (
            _one(v, n)
            for v, n in [
                (region, "region"),
                (occupation, "occupation"),
                (employer, "employer"),
                (industry, "industry"),
                (seniority, "seniority"),
            ]
        )
        if not skills and not categories:
            raise ToolError(
                "Give at least one skill or category. Every result also has total_ads: the number of ads matching "
                "the filters, with or without the skill."
            )
        if len(skills) + len(categories) > 5:
            raise ToolError(
                f"At most 5 skills and categories per call (got {len(skills) + len(categories)}): split them over "
                "several calls."
            )
        warnings, found, found_categories = [], [], []
        for term, kind, out in [(t, "skill", found) for t in skills] + [
            (t, "category", found_categories) for t in categories
        ]:
            r = resolver.resolve(term, kind)
            if r.match:
                out.append({"term": term, **r.match})
            else:
                warnings.append(_not_found(r, kind) + " It was left out.")
        if not found and not found_categories:
            raise ToolError(" ".join(warnings))
        filters = {
            k: v
            for k, v in {
                "region": resolved(region, "region"),
                "occupation": resolved(occupation, "occupation"),
                "employer": resolved(employer, "employer"),
                "industry": resolved(industry, "industry"),
                "seniority": (resolved(seniority, "seniority") or {}).get("id"),
            }.items()
            if v is not None
        }
        seniority = filters.get("seniority")
        names = filters.get("employer", {}).get("names", [])
        if len(names) > 1:
            shown = ", ".join(names[:8]) + (f" and {len(names) - 8} more" if len(names) > 8 else "")
            warnings.append(
                f"The employer filter matched {len(names)} employer names ({shown}); they may be different "
                "companies: say which were included."
            )
        f = db.Filters(
            region=filters.get("region", {}).get("id"),
            occupation=filters.get("occupation", {}).get("id"),
            employers=tuple(filters.get("employer", {}).get("names", ())),
            industry=filters.get("industry", {}).get("id"),
            seniority=seniority,
        )
        wanted = {s["id"]: [s["id"]] for s in found} | {
            f"category:{c['id']}": resolver.members[c["id"]] for c in found_categories
        }
        names = {s["id"]: s["name"] for s in found} | {
            f"category:{c['id']}": f"{c['id']} (category)" for c in found_categories
        }
        cur = con.cursor()  # one cursor per call: tool calls may run in parallel threads
        series: dict[str, dict] = {}
        for period, key, hits, total in db.trends(cur, wanted, start, end, granularity, f):
            row = series.setdefault(_label(period, granularity), {"total_ads": total, "skills": {}})
            row["skills"][names[key]] = {
                "ads_with_skill": hits,
                "share": round(hits / total, 4) if total else None,
            }
        empty = [p for p, r in series.items() if r["total_ads"] == 0]
        small = [p for p, r in series.items() if 0 < r["total_ads"] < SMALL_SAMPLE]
        if empty:
            warnings.append(f"No ads match the filters in {_some(empty)}: share is null there.")
        if small:
            warnings.append(f"Fewer than {SMALL_SAMPLE} ads in {_some(small)}: those shares are unreliable.")
        if f.industry and start < INDUSTRY_FROM:
            warnings.append("Industry is only known for ads from 2021 on; earlier periods have no ads.")
        if seniority:
            unknown = db.unknown_seniority_share(cur, start, end, f)
            if unknown:
                warnings.append(
                    f"{unknown:.0%} of the ads matching the other filters have unknown seniority and are not counted."
                )
        if end == last_month:
            warnings.append(f"The last period is partial: the data runs to {meta['data_as_of']}.")
        return {
            "skills": found,
            "categories": found_categories,
            "filters": filters,
            "from_month": f"{start:%Y-%m}",
            "to_month": f"{end:%Y-%m}",
            "granularity": granularity,
            "series": [{"period": p, **r} for p, r in series.items()],
            "found_by": {names[k]: v for k, v in db.layer_counts(cur, wanted, start, end, f).items()},
            "warnings": warnings,
            "data_as_of": str(meta["data_as_of"]),
            "methodology": "jobmarket://methodology",
        }

    @mcp.tool(annotations=READ_ONLY)
    def resolve_terms(
        terms: Annotated[list[str], Field(min_length=1, max_length=20)],
        kind: Literal["skill", "category", "region", "occupation", "industry", "employer", "seniority"],
    ) -> dict[str, Any]:
        """Map free-text terms to what skill_trends will use: a canonical skill, skill category, county, occupation,
        SNI industry, seniority level, or the employer names a term matches. Unmatched terms come back with
        candidates (close spellings, names containing the term). Use it when unsure how a term will be read."""
        results = [resolver.resolve(t, kind) for t in terms]
        return {"results": [{"term": r.term, "match": r.match, "candidates": r.candidates} for r in results]}

    @mcp.tool(annotations=READ_ONLY)
    def list_dimensions(
        kind: Literal["skills", "categories", "regions", "occupations", "industries", "seniority"],
        query: Annotated[str | None, Field(description="Only entries whose name or alias contains this")] = None,
    ) -> dict[str, Any]:
        """Browse what skill_trends can filter or count by: the skills (with category and ads), skill categories
        (with their skills), counties,
        occupations and occupation groups, SNI industries, or seniority levels; each with its number of ads."""
        entries = resolver.entries[{v: k for k, v in PLURAL.items()}[kind]]
        if kind == "seniority":
            note = f"From rules on the title and text; {unknown_share:.1%} of ads are 'unknown'."
            return {"items": [e.public() for e in entries], "note": note}
        text = (query or "").strip().casefold()
        return {"items": [e.public() for e in entries if not text or any(text in t for t in e.terms)]}

    @mcp.resource("jobmarket://methodology", name="methodology", mime_type="text/markdown")
    def methodology() -> str:
        """Data dictionary, extraction method, measured accuracy, known biases and limitations."""
        return METHODOLOGY.read_text() + (
            f"\n## This data file\n\ndata_as_of {meta['data_as_of']}, pipeline {meta['pipeline_version']}, "
            f"dictionary v{meta['dictionary_version']}, industry register {meta['industry_register']}, "
            f"rows {meta['row_counts']}.\n"
        )

    @mcp.prompt()
    def market_brief(role: str, region: str = "Stockholm") -> str:
        """A short, data-backed brief on the skills a role asks for in a region, and how they changed since 2016."""
        return (
            f"Write a short market brief on {role} jobs in {region}, from the Swedish job-ad data.\n"
            f"1. Pick 5-10 skills that matter for {role}; check unclear ones with resolve_terms (kind 'skill').\n"
            f"2. If an occupation fits the role (resolve_terms, kind 'occupation'), use it as a filter; else don't.\n"
            f"3. Call skill_trends in groups of up to 5 skills, region '{region}', granularity 'year'.\n"
            "   Add a category (list_dimensions, kind 'categories') when a whole group matters, e.g. 'llm'.\n"
            "4. Write about 200 words: which skills are most asked for now (share), which grew or shrank most since "
            "2016, and one surprise. Use the numbers exactly as returned, give data_as_of, pass on warnings, and "
            "end with one line on the limits (ads on Platsbanken only; trends, not market size)."
        )

    return mcp


def main() -> None:
    parser = argparse.ArgumentParser(prog="se-jobmarket-mcp", description="Skill trends in Swedish Data/IT job ads.")
    parser.add_argument("--http", action="store_true", help="serve Streamable HTTP on $PORT (default 8000)")
    args = parser.parse_args()
    server = create_server(data.locate())
    if args.http:
        hosted.run(server, int(os.environ.get("PORT", "8000")))
    else:
        server.run("stdio")


if __name__ == "__main__":
    main()
