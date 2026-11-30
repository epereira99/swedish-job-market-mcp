"""A tiny served database, built by the real `build_db.build` from hand-written pipeline outputs.

Six ads, small enough to check every number by hand:

| ad | month   | counties | occupation     | employer       | seniority | SNI | skills (layer)                        |
|----|---------|----------|----------------|----------------|-----------|-----|---------------------------------------|
| a1 | 2016-01 | 01       | developer      | Acme AB        | junior    |     | python (1, 2)                         |
| a2 | 2016-02 | 01, 14   | data scientist | Beta AB        | senior    |     | kubernetes (2)                        |
| a3 | 2016-02 | 14       | developer      | Acme AB        | unknown   |     | python (2)                            |
| a4 | 2016-07 | none     | developer      | Gamma          | unknown   |     |                                       |
| a5 | 2021-03 | 01       | data scientist | Acme Sweden AB | senior    | 62  | python (1, 2), k8s (2), terraform (2) |
| a6 | 2021-03 | 01       | developer      | Delta AB       | junior    | 78  | terraform (2)                         |
"""

import pytest

from se_jobmarket_mcp.pipeline.build_db import build
from se_jobmarket_mcp.pipeline.download import write_parquet

ADS_COLUMNS = {
    "source_id": "VARCHAR",
    "published_at": "TIMESTAMP",
    "headline": "VARCHAR",
    "description": "VARCHAR",
    "region_codes": "VARCHAR[]",
    "region_code": "VARCHAR",
    "region": "VARCHAR",
    "municipality_code": "VARCHAR",
    "occupation_id": "VARCHAR",
    "occupation_group_id": "VARCHAR",
    "employer_name": "VARCHAR",
    "employer_org_nr": "VARCHAR",
    "language": "VARCHAR",
    "working_hours": "VARCHAR",
}
SKILL_COLUMNS = {"source_id": "VARCHAR", "skill_id": "VARCHAR", "term": "VARCHAR", "confidence": "DOUBLE"}
COUNTY = {"01": "Stockholms län", "14": "Västra Götalands län"}


def _ad(source_id, day, counties, occupation, employer, org_nr=None):
    return {
        "source_id": source_id,
        "published_at": f"{day}T09:00:00",
        "headline": "Utvecklare",
        "description": "Ring Anna på 070-123 45 67",  # must never reach the served file
        "region_codes": counties,
        "region_code": counties[0] if counties else None,
        "region": COUNTY[counties[0]] if counties else None,
        "municipality_code": None,
        "occupation_id": occupation,
        "occupation_group_id": "grp_dev",
        "employer_name": employer,
        "employer_org_nr": org_nr,
        "language": "sv",
        "working_hours": "full_time",
    }


ADS = [
    _ad("a1", "2016-01-10", ["01"], "occ_dev", "Acme AB"),
    _ad("a2", "2016-02-05", ["01", "14"], "occ_ds", "Beta AB"),
    _ad("a3", "2016-02-20", ["14"], "occ_dev", "Acme AB"),
    _ad("a4", "2016-07-01", [], "occ_dev", "Gamma"),
    _ad("a5", "2021-03-01", ["01"], "occ_ds", "Acme Sweden AB", "5560000001"),
    _ad("a6", "2021-03-15", ["01"], "occ_dev", "Delta AB", "5560000002"),
]
SENIORITY = {"a1": "junior", "a2": "senior", "a3": "unknown", "a4": "unknown", "a5": "senior", "a6": "junior"}
LAYER1 = [("a1", "python"), ("a5", "python")]
LAYER2 = [("a1", "python"), ("a2", "kubernetes"), ("a3", "python"), ("a5", "python"), ("a5", "kubernetes")]
LAYER2 += [("a5", "terraform"), ("a6", "terraform"), ("gone", "python")]  # "gone" is not in the ads: dropped
DICTIONARY = {
    "version": 9,
    "skills": [
        {"id": "python", "name": "Python", "category": "language"},
        {"id": "kubernetes", "name": "Kubernetes", "category": "devops", "aliases": ["k8s"]},
        {"id": "terraform", "name": "Terraform", "category": "devops"},
    ],
}
TAXONOMY = {
    "occupations": {"occ_dev": "Mjukvaruutvecklare", "occ_ds": "Data scientist"},
    "groups": {"grp_dev": {"name": "Mjukvaru- och systemutvecklare m.fl.", "ssyk": "2512"}},
    "industries": {"62": "Dataprogrammering, datakonsultverksamhet o.d.", "78": "Arbetsförmedling, bemanning"},
}


def _skills(pairs):
    return [{"source_id": a, "skill_id": s, "term": s, "confidence": None} for a, s in pairs]


@pytest.fixture(scope="session")
def fixture_db(tmp_path_factory):
    d = tmp_path_factory.mktemp("served")
    write_parquet(ADS, d / "ads.parquet", ADS_COLUMNS)
    write_parquet(
        [{"source_id": a, "seniority": s, "method": "rules", "signal": ""} for a, s in SENIORITY.items()],
        d / "seniority.parquet",
        {"source_id": "VARCHAR", "seniority": "VARCHAR", "method": "VARCHAR", "signal": "VARCHAR"},
    )
    write_parquet(
        [
            {"source_id": "a5", "industry_sni": "62010", "register_file": "test.txt"},
            {"source_id": "a6", "industry_sni": "78100", "register_file": "test.txt"},
        ],
        d / "industry.parquet",
        {"source_id": "VARCHAR", "industry_sni": "VARCHAR", "register_file": "VARCHAR"},
    )
    write_parquet(_skills(LAYER1), d / "layer1.parquet", SKILL_COLUMNS)
    write_parquet(_skills(LAYER2), d / "layer2.parquet", SKILL_COLUMNS)
    out = d / "jobmarket.duckdb"
    layers = {1: d / "layer1.parquet", 2: d / "layer2.parquet"}
    build(out, d / "ads.parquet", d / "seniority.parquet", d / "industry.parquet", layers, DICTIONARY, TAXONOMY)
    return out
