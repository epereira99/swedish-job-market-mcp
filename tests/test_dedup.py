import duckdb

from se_jobmarket_mcp.pipeline.dedup import dedup
from se_jobmarket_mcp.pipeline.download import write_parquet
from se_jobmarket_mcp.pipeline.filter import COLUMNS


def row(
    source_id,
    source="archive:2025",
    published_at="2025-03-12T08:00:00",
    headline="Data Engineer",
    org_nr="5566396387",
    employer="Acme AB",
    version_ts=None,
    **extra,
) -> dict:
    return (
        dict.fromkeys(COLUMNS)
        | {
            "source_id": source_id,
            "source": source,
            "published_at": published_at,
            "headline": headline,
            "employer_org_nr": org_nr,
            "employer_name": employer,
            "version_ts": version_ts,
        }
        | extra
    )


def run(tmp_path, rows) -> duckdb.DuckDBPyConnection:
    path = tmp_path / "interim.parquet"
    write_parquet(rows, path)  # exercises the real schema/Parquet path
    con = duckdb.connect()
    con.sql(f"create table interim as select * from read_parquet('{path}')")
    dedup(con)
    return con


def ids(con):
    return sorted(r[0] for r in con.sql("select source_id from ads").fetchall())


def test_same_ad_from_archive_and_api_keeps_archive(tmp_path):
    con = run(tmp_path, [row("1", source="historical_api", version_ts=9), row("1")])
    assert con.sql("select source from versions").fetchall() == [("archive:2025",)]


def test_api_versions_keep_newest(tmp_path):
    con = run(
        tmp_path,
        [
            row("1", source="historical_api", version_ts=1, headline="old"),
            row("1", source="historical_api", version_ts=2, headline="new"),
        ],
    )
    assert con.sql("select headline from versions").fetchall() == [("new",)]


def test_ad_in_two_archive_files_keeps_the_later_copy_every_time(tmp_path):
    copies = [
        row("1", source="archive:2019", published_at="2019-12-11T10:00:00"),
        row("1", source="archive:2020", published_at="2020-02-26T08:00:00"),
    ]
    for rows in (copies, copies[::-1]):  # input order must not matter
        con = run(tmp_path, rows)
        assert con.sql("select source from versions").fetchall() == [("archive:2020",)]


def test_ad_listed_once_per_workplace_keeps_every_county_and_the_same_row(tmp_path):
    copies = [row("1", region_code="01", vacancies=1), row("1", region_code="14", vacancies=2)]
    for rows in (copies, copies[::-1]):
        con = run(tmp_path, rows)
        assert con.sql("select region_codes, vacancies from ads").fetchall() == [(["01", "14"], 2)]


def test_repost_same_month_counts_once_ignoring_case_and_spaces(tmp_path):
    con = run(
        tmp_path,
        [
            row("1", published_at="2025-03-02T08:00:00"),
            row("2", published_at="2025-03-20T08:00:00", headline="  data   ENGINEER "),
        ],
    )
    assert ids(con) == ["1"]  # earliest kept


def test_different_month_employer_or_headline_are_kept(tmp_path):
    con = run(
        tmp_path,
        [
            row("1"),
            row("2", published_at="2025-04-12T08:00:00"),
            row("3", org_nr="5560000000"),
            row("4", headline="Data Scientist"),
        ],
    )
    assert ids(con) == ["1", "2", "3", "4"]


def test_employer_falls_back_to_name_without_org_nr(tmp_path):
    con = run(
        tmp_path,
        [
            row("1", org_nr=None, employer="Acme AB"),
            row("2", org_nr=None, employer="acme ab"),
            row("3", org_nr=None, employer="Other AB"),
        ],
    )
    assert ids(con) == ["1", "3"]


def test_cross_api_duplicate_without_shared_id_is_merged(tmp_path):
    con = run(tmp_path, [row("hashA", source="jobsearch"), row("777", source="historical_api")])
    assert con.sql("select count(*) from ads").fetchall() == [(1,)]


def test_repost_group_keeps_all_counties_and_largest_vacancy_count(tmp_path):
    con = run(
        tmp_path,
        [
            row("1", region_code="14", vacancies=1),
            row("2", region_code="01", vacancies=3),
            row("3", region_code="01", vacancies=1),
            row("4", region_code=None, vacancies=None),
            row("5", headline="Solo", region_code=None, vacancies=None),
        ],
    )
    got = con.sql("select source_id, region_codes, vacancies from ads order by 1").fetchall()
    assert got == [("1", ["01", "14"], 3), ("5", [], None)]


def test_repost_group_keeps_the_data_it_field_copy(tmp_path):
    # the same posting filed under another occupation first (C29): the Data/IT-field copy stays the kept id
    rows = [
        row("1", published_at="2025-03-01T08:00:00", included_by="title"),
        row("2", published_at="2025-03-20T08:00:00", included_by="field"),
    ]
    assert ids(run(tmp_path, rows)) == ["2"]
