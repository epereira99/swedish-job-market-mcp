"""The checks that gate every data release (pipeline/publish.py), on copies of the fixture database."""

import hashlib
import json
import shutil
from datetime import date

import duckdb

from se_jobmarket_mcp.pipeline.publish import manifest, problems, stage

TODAY = date(2021, 3, 20)  # the fixture's data_as_of is 2021-03-15


def test_manifest_and_staging(fixture_db, tmp_path):
    new = manifest(fixture_db)
    sha = hashlib.sha256(fixture_db.read_bytes()).hexdigest()
    assert new["version"] == f"2021-03-15-{sha[:8]}" and new["sha256"] == sha and new["row_counts"]["ads"] == 6
    stage(fixture_db, new, tmp_path / "publish")
    assert json.loads((tmp_path / "publish/latest.json").read_text()) == {"version": new["version"]}
    assert (tmp_path / "publish" / new["version"] / "jobmarket.duckdb").read_bytes() == fixture_db.read_bytes()


def test_thin_months_old_data_and_shrinking_releases_fail(fixture_db):
    new = manifest(fixture_db)
    issues = problems(fixture_db, new, None, TODAY)
    assert "2016-01: only 1 ads (expected at least 1000)" in issues and "2016-03: only 0 ads" in " ".join(issues)
    assert not any("old" in i for i in issues)

    previous = new | {"data_as_of": "2021-03-15", "row_counts": {"ads": 7}}
    issues = problems(fixture_db, new, previous, date(2021, 4, 1))
    assert any("days old" in i for i in issues) and any("not newer" in i for i in issues)
    assert "6 ads, down from 7 in the served version (more than 2%)" in issues


def test_an_extra_column_blocks_the_release(fixture_db, tmp_path):
    db = tmp_path / "leak.duckdb"
    shutil.copy(fixture_db, db)
    with duckdb.connect(str(db)) as con:
        con.sql("alter table ads add column description varchar")
    issues = problems(db, manifest(db), None, TODAY)
    assert len(issues) == 1 and issues[0].startswith("table ads:") and "'description']" in issues[0]


def test_a_personal_identity_number_blocks_the_release(fixture_db, tmp_path):
    message = "1 ads have a personal identity number as employer_org_nr"
    assert message not in problems(fixture_db, manifest(fixture_db), None, TODAY)
    db = tmp_path / "personal.duckdb"
    shutil.copy(fixture_db, db)
    with duckdb.connect(str(db)) as con:
        con.sql("update ads set employer_org_nr = '9001011234' where ad_id = (select min(ad_id) from ads)")
    assert message in problems(db, manifest(db), None, TODAY)
