import zipfile

import duckdb
import httpx
import pytest

from se_jobmarket_mcp.pipeline import industry
from se_jobmarket_mcp.pipeline.download import write_parquet
from se_jobmarket_mcp.pipeline.industry import REGISTER_COLUMNS, join, register_rows

HEADER = "ForAndrTyp\tNamn\tNg1\tNg2\tPeOrgNr\n"


def test_register_rows_keep_org_nr_and_primary_sni_only():
    lines = iter(
        [
            HEADER,
            "1\tAcme AB\t62100\t70220\t165561234567\r\n",  # "16" + org nr; Ng1 is the primary SNI
            "1\tNo Industry AB\t00000\t\t165560000001\n",  # unknown industry
            "1\tBroken\t\t\t5561\n",
        ]
    )
    assert list(register_rows(lines)) == [{"org_nr": "5561234567", "sni": "62100"}]


def test_join_gives_one_row_per_ad_with_a_known_employer(tmp_path):
    register, ads, out = tmp_path / "r.parquet", tmp_path / "a.parquet", tmp_path / "i.parquet"
    write_parquet([{"org_nr": "5561234567", "sni": "62100"}], register, REGISTER_COLUMNS)
    rows = [
        {"source_id": "1", "employer_org_nr": "5561234567"},
        {"source_id": "2", "employer_org_nr": None},  # before 2021: no org nr
        {"source_id": "3", "employer_org_nr": "5569999999"},  # not in the register
    ]
    write_parquet(rows, ads, {"source_id": "VARCHAR", "employer_org_nr": "VARCHAR"})
    join(duckdb.connect(), register, ads, "scb_bulkfil_test.txt", out)
    assert duckdb.sql(f"select * from '{out}'").fetchall() == [("1", "62100", "scb_bulkfil_test.txt")]


def test_download_register_rejects_a_non_zip_body(tmp_path, monkeypatch):
    # 2026-12-28: the server answered 200 with a non-zip body, which was saved and crashed the next step
    page = httpx.Response(200, content=b"<html>maintenance</html>", request=httpx.Request("GET", "https://x"))
    monkeypatch.setattr(industry.httpx, "get", lambda *a, **k: page)
    out = tmp_path / "scb.zip"
    with pytest.raises(zipfile.BadZipFile):
        industry.download_register(out)
    assert not out.exists()


def test_refresh_register_keeps_the_previous_register_when_the_download_fails(tmp_path):
    register = tmp_path / "scb_sni.parquet"

    def down():
        raise zipfile.BadZipFile("File is not a zip file")

    with pytest.raises(zipfile.BadZipFile):  # first run: nothing to fall back on
        industry.refresh_register(register, download=down)
    write_parquet([{"org_nr": "5561234567", "sni": "62100"}], register, REGISTER_COLUMNS)
    register.with_suffix(".source").write_text("scb_bulkfil_old.txt")
    assert industry.refresh_register(register, download=down) == "scb_bulkfil_old.txt"
    assert duckdb.sql(f"select * from '{register}'").fetchall() == [("5561234567", "62100")]
