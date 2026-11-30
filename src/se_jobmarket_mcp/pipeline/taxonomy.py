"""Names for the codes in the ads (occupations, occupation groups, SNI industries), from the JobTech Taxonomy.

Saved once to a local copy (`config.TAXONOMY_JSON`): the Taxonomy API is only guaranteed in office hours (CLAUDE.md §8).
Occupation concepts are fetched by the ids the ads use, deprecated ones included, so old ads keep their names.

Run: uv run python -m se_jobmarket_mcp.pipeline.taxonomy
"""

import json

import duckdb
import httpx

from se_jobmarket_mcp import config
from se_jobmarket_mcp.pipeline.download import TIMEOUT, _retry


def _query(query: str) -> list[dict]:
    response = _retry(
        lambda: httpx.get(config.TAXONOMY_GRAPHQL, params={"query": query}, timeout=TIMEOUT).raise_for_status()
    )
    return response.json()["data"]["concepts"]


def fetch(occupation_ids: list[str], group_ids: list[str]) -> dict:
    ids = occupation_ids + group_ids
    concepts = [  # in chunks: ~1,000 ids (C29) make a GET URL too long
        c
        for start in range(0, len(ids), 100)
        for c in _query(
            f"{{ concepts(id: {json.dumps(ids[start : start + 100])}, include_deprecated: true) "
            "{ id type preferred_label ssyk_code_2012 } }"
        )
    ]
    sni = _query('{ concepts(type: "sni-level-2") { preferred_label sni_level_code_2007 } }')
    return {
        "occupations": {c["id"]: c["preferred_label"] for c in concepts if c["type"] == "occupation-name"},
        "groups": {
            c["id"]: {"name": c["preferred_label"], "ssyk": c["ssyk_code_2012"]}
            for c in concepts
            if c["type"] == "ssyk-level-4"
        },
        "industries": {c["sni_level_code_2007"]: c["preferred_label"] for c in sni},
    }


def main() -> None:
    con = duckdb.connect()
    ads = f"read_parquet('{config.ADS_PARQUET}')"
    occupations = [
        r[0]
        for r in con.sql(
            f"select distinct occupation_id from {ads} where occupation_id is not null order by 1"
        ).fetchall()
    ]
    groups = [
        r[0]
        for r in con.sql(
            f"select distinct occupation_group_id from {ads} where occupation_group_id is not null order by 1"
        ).fetchall()
    ]
    taxonomy = fetch(occupations, groups)
    missing = set(occupations) - set(taxonomy["occupations"]) | set(groups) - set(taxonomy["groups"])
    if missing:
        raise SystemExit(f"Taxonomy has no name for {sorted(missing)}")
    config.TAXONOMY_JSON.write_text(json.dumps(taxonomy, ensure_ascii=False, indent=1))
    print({k: len(v) for k, v in taxonomy.items()})


if __name__ == "__main__":
    main()
