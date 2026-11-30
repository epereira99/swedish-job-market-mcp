"""Step 6: the served DuckDB file, from the pipeline's Parquet outputs (CLAUDE.md §5.1 "Served output").

No ad text, headlines or contact data: only codes, the employer, labels and skill hits. Industry is the 2-digit SNI
division (DECISIONS P3). The file is written next to the target and renamed into place, so a failed build never
leaves a half-written file behind.

Run: uv run python -m se_jobmarket_mcp.pipeline.build_db
"""

import json
from importlib.metadata import version
from pathlib import Path

import duckdb

from se_jobmarket_mcp import config
from se_jobmarket_mcp.pipeline.extract_skills import load_dictionary

PIPELINE_VERSION = version("se-jobmarket-mcp")


def build(
    out: Path,
    ads: Path,
    seniority: Path,
    industry: Path,
    layers: dict[int, Path],
    dictionary: dict,
    taxonomy: dict,
) -> dict:
    """Write the served file to `out`; returns its row counts."""
    tmp = out.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    con = duckdb.connect(str(tmp))
    con.sql(f"""
        create table ads as
        select a.source_id ad_id, date_trunc('month', a.published_at)::date as month, a.region_codes,
               a.municipality_code, a.occupation_id, a.occupation_group_id, a.employer_name, a.employer_org_nr,
               left(i.industry_sni, 2) industry_sni, coalesce(s.seniority, 'unknown') seniority, a.language,
               a.working_hours
        from read_parquet('{ads}') a
        left join read_parquet('{seniority}') s using (source_id)
        left join read_parquet('{industry}') i using (source_id)
        order by month, ad_id""")
    con.sql(
        "create table ad_skills as "
        + " union all ".join(
            f"select distinct source_id ad_id, skill_id, {layer}::tinyint layer, confidence "
            f"from read_parquet('{path}') where source_id in (select ad_id from ads)"
            for layer, path in sorted(layers.items())
        )
    )
    con.sql("create table skills (skill_id varchar, name varchar, category varchar, aliases varchar[])")
    con.executemany(
        "insert into skills values (?, ?, ?, ?)",
        [
            (s["id"], s["name"], s["category"], [*s.get("aliases", []), *s.get("exact", [])])
            for s in dictionary["skills"]
        ],
    )
    con.sql(f"""
        create table regions as  -- the county name as the ads write it; 2016-17 ads only have a municipality
        select region_code, mode(region) name from read_parquet('{ads}')
        where region_code is not null and region is not null group by 1 order by 1""")
    con.sql("create table occupations (occupation_id varchar, name varchar)")
    con.executemany("insert into occupations values (?, ?)", list(taxonomy["occupations"].items()))
    con.sql("create table occupation_groups (group_id varchar, name varchar, ssyk varchar)")
    con.executemany(
        "insert into occupation_groups values (?, ?, ?)",
        [(k, v["name"], v["ssyk"]) for k, v in taxonomy["groups"].items()],
    )
    con.sql("create table industries (industry_sni varchar, name varchar)")
    con.executemany("insert into industries values (?, ?)", list(taxonomy["industries"].items()))
    counts = {t: con.sql(f"select count(*) from {t}").fetchall()[0][0] for t in ("ads", "ad_skills", "skills")}
    register = con.sql(f"select any_value(register_file) from read_parquet('{industry}')").fetchall()[0][0]
    con.execute(
        f"create table meta as select (select max(published_at)::date from read_parquet('{ads}')) data_as_of, "
        "? pipeline_version, "
        "? dictionary_version, ? industry_register, ? row_counts",
        [PIPELINE_VERSION, dictionary["version"], register, json.dumps(counts)],
    )
    con.close()
    tmp.replace(out)
    return counts


def main() -> None:
    counts = build(
        config.DB_PATH,
        config.ADS_PARQUET,
        config.SENIORITY_PARQUET,
        config.INDUSTRY_PARQUET,
        {1: config.SKILLS_DIR / "layer1.parquet", 2: config.SKILLS_DIR / "layer2.parquet"},
        load_dictionary(),
        json.loads(config.TAXONOMY_JSON.read_text()),
    )
    print(counts, f"{config.DB_PATH.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
