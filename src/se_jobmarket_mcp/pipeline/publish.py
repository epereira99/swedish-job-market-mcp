"""Step 7: validate the served file, then stage it as a new version for the bucket (CLAUDE.md §5.1 "Refresh").

If any check fails, the script exits non-zero and stages nothing, so the refresh workflow uploads and deploys nothing
and the service stays on the last good version. The checks:
- exactly the expected tables and columns: no ad text, headlines or contact data can reach the served file;
- no employer number is a personal identity number (a sole trader's organisation number is one);
- every complete month since 2016 has at least MIN_MONTH_ADS ads, and MIN_SKILL_COVERAGE of ads have a skill;
- compared with the version being served: no fewer than MIN_KEPT of its ads, and newer data (`data_as_of`);
- the data is at most MAX_AGE_DAYS old.

Staged in data/publish/: `<version>/jobmarket.duckdb`, `<version>/manifest.json` and `latest.json`, where the version
is `<data_as_of>-<first 8 hex of the sha256>`. Upload the version folder first and `latest.json` last.
Run: uv run python -m se_jobmarket_mcp.pipeline.publish
"""

import hashlib
import json
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

import duckdb
import httpx

from se_jobmarket_mcp import config, data

SCHEMA = {
    "ads": [
        "ad_id",
        "month",
        "region_codes",
        "municipality_code",
        "occupation_id",
        "occupation_group_id",
        "employer_name",
        "employer_org_nr",
        "industry_sni",
        "seniority",
        "language",
        "working_hours",
    ],
    "ad_skills": ["ad_id", "skill_id", "layer", "confidence"],
    "skills": ["skill_id", "name", "category", "aliases"],
    "regions": ["region_code", "name"],
    "occupations": ["occupation_id", "name"],
    "occupation_groups": ["group_id", "name", "ssyk"],
    "industries": ["industry_sni", "name"],
    "meta": ["data_as_of", "pipeline_version", "dictionary_version", "industry_register", "row_counts"],
}
MIN_MONTH_ADS = 1000  # the smallest complete month so far has 1,467
MIN_SKILL_COVERAGE = 0.90  # 93.7% of ads have at least one skill (every year 92-95%)
MIN_KEPT = 0.98  # dedup and closed-ad churn can drop a few ads between builds, never many
MAX_AGE_DAYS = 7
PUBLISH_DIR = config.DATA_DIR / "publish"


def manifest(db: Path) -> dict:
    con = duckdb.connect(str(db), read_only=True)
    data_as_of, pipeline, dictionary, counts = con.sql(
        "select data_as_of, pipeline_version, dictionary_version, row_counts from meta"
    ).fetchall()[0]
    digest = hashlib.sha256()
    with db.open("rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    sha = digest.hexdigest()
    return {
        "version": f"{data_as_of}-{sha[:8]}",
        "data_as_of": str(data_as_of),
        "sha256": sha,
        "size": db.stat().st_size,
        "pipeline_version": pipeline,
        "dictionary_version": dictionary,
        "row_counts": json.loads(counts),
    }


def problems(db: Path, new: dict, previous: dict | None, today: date) -> list[str]:
    con = duckdb.connect(str(db), read_only=True)
    found = dict(
        con.sql("""select table_name, list(column_name order by ordinal_position)
                   from information_schema.columns group by 1""").fetchall()
    )
    issues = [f"table {t}: columns {found.get(t)}, expected {c}" for t, c in SCHEMA.items() if found.get(t) != c]
    issues += [f"unexpected table {t}: {cols}" for t, cols in found.items() if t not in SCHEMA]
    if issues:
        return issues  # the other checks assume the schema
    # a company's third digit is at least 2; in a personal identity number it starts the birth month, so 0 or 1
    personal = con.sql("select count(*) from ads where substr(employer_org_nr, 3, 1) in ('0', '1')").fetchall()[0][0]
    if personal:
        issues.append(f"{personal} ads have a personal identity number as employer_org_nr")
    as_of = date.fromisoformat(new["data_as_of"])
    months = dict(
        con.execute(
            "select strftime(month, '%Y-%m'), count(*) from ads where month < date_trunc('month', ?::date) group by 1",
            [as_of],
        ).fetchall()
    )
    m = date(config.FIRST_YEAR, 1, 1)
    while m < as_of.replace(day=1):
        if (n := months.get(f"{m:%Y-%m}", 0)) < MIN_MONTH_ADS:
            issues.append(f"{m:%Y-%m}: only {n} ads (expected at least {MIN_MONTH_ADS})")
        m = (m + timedelta(days=32)).replace(day=1)
    coverage = con.sql("select avg((ad_id in (select ad_id from ad_skills))::int) from ads").fetchall()[0][0]
    if coverage < MIN_SKILL_COVERAGE:
        issues.append(f"only {coverage:.1%} of ads have a skill (expected at least {MIN_SKILL_COVERAGE:.0%})")
    if as_of < today - timedelta(days=MAX_AGE_DAYS):
        issues.append(f"data_as_of {as_of} is more than {MAX_AGE_DAYS} days old: did the API tail download fail?")
    if previous:
        if as_of <= date.fromisoformat(previous["data_as_of"]):
            issues.append(f"data_as_of {as_of} is not newer than the served {previous['data_as_of']}")
        kept, before = new["row_counts"]["ads"], previous["row_counts"]["ads"]
        if kept < MIN_KEPT * before:
            issues.append(f"{kept} ads, down from {before} in the served version (more than {1 - MIN_KEPT:.0%})")
    return issues


def served_manifest(client: httpx.Client) -> dict | None:
    """The manifest of the version `latest.json` points to, or None before the first publish."""
    response = client.get(f"{data._url()}/latest.json")
    if response.status_code == 404:
        return None
    version = response.raise_for_status().json()["version"]
    return client.get(f"{data._url()}/{version}/manifest.json").raise_for_status().json()


def stage(db: Path, new: dict, out: Path) -> None:
    shutil.rmtree(out, ignore_errors=True)
    (out / new["version"]).mkdir(parents=True)
    shutil.copy2(db, out / new["version"] / data.FILE)
    (out / new["version"] / "manifest.json").write_text(json.dumps(new, indent=1))
    (out / "latest.json").write_text(json.dumps({"version": new["version"]}))


def main() -> None:
    new = manifest(config.DB_PATH)
    with httpx.Client(timeout=data.TIMEOUT, follow_redirects=True) as client:
        previous = served_manifest(client)
    if issues := problems(config.DB_PATH, new, previous, date.today()):
        print("Validation failed, nothing staged:\n- " + "\n- ".join(issues), file=sys.stderr)
        raise SystemExit(1)
    stage(config.DB_PATH, new, PUBLISH_DIR)
    print(json.dumps(new | {"previous": previous and previous["version"]}, indent=1))


if __name__ == "__main__":
    main()
