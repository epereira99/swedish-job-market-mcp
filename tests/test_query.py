"""The served file and the SQL layer, on the fixture database (tests/conftest.py)."""

from datetime import date

import pytest

from se_jobmarket_mcp import query as db
from se_jobmarket_mcp.resolve import Resolver

Q1, Q4 = date(2016, 1, 1), date(2016, 10, 1)


@pytest.fixture
def con(fixture_db):
    return db.connect(fixture_db)


def test_served_file_has_no_text_or_contact_fields(con):
    columns = {r[0] for r in con.sql("describe ads").fetchall()}
    assert columns == {
        "ad_id", "month", "region_codes", "municipality_code", "occupation_id", "occupation_group_id",
        "employer_name", "employer_org_nr", "industry_sni", "seniority", "language", "working_hours",
    }  # fmt: skip
    every_value = con.sql("select string_agg(columns(*)::varchar, ' ') from ads").fetchall()[0]
    assert not any("070-123" in (v or "") for v in every_value)


def test_build_keeps_only_served_ads_and_2_digit_industry(con):
    assert con.sql("select count(*) from ad_skills where ad_id = 'gone'").fetchall() == [(0,)]
    assert con.sql("select ad_id, industry_sni from ads where industry_sni is not null order by 1").fetchall() == [
        ("a5", "62"),
        ("a6", "78"),
    ]
    assert db.meta(con)["data_as_of"] == date(2021, 3, 15)


def _hand_written(con, skill, where="true"):
    """The same numbers, written the obvious way: per quarter, ads matching `where` and those with the skill."""
    return con.sql(f"""
        select date_trunc('quarter', month)::date, count(*) filter (where ad_id in
               (select ad_id from ad_skills where skill_id = '{skill}')), count(*)
        from ads where month between '2016-01-01' and '2016-12-01' and {where} group by 1 order by 1""").fetchall()


@pytest.mark.parametrize(
    ("filters", "where"),
    [
        (db.Filters(), "true"),
        (db.Filters(region="14"), "list_contains(region_codes, '14')"),
        (db.Filters(seniority="unknown"), "seniority = 'unknown'"),
        (db.Filters(occupation="grp_dev", employers=("Acme AB",)), "employer_name = 'Acme AB'"),
    ],
)
@pytest.mark.parametrize("skill", ["python", "kubernetes"])
def test_trends_match_hand_written_sql(con, filters, where, skill):
    rows = db.trends(con, {skill: [skill]}, Q1, date(2016, 12, 1), "quarter", filters)
    assert [(p, hits, total) for p, _, hits, total in rows if total] == _hand_written(con, skill, where)


def test_trends_known_values_and_empty_periods(con):
    rows = db.trends(con, {"python": ["python"], "kubernetes": ["kubernetes"]}, Q1, Q4, "quarter", db.Filters())
    assert rows == [
        (date(2016, 1, 1), "python", 2, 3),  # a1, a3 of a1-a3
        (date(2016, 1, 1), "kubernetes", 1, 3),
        (date(2016, 4, 1), "python", 0, 0),  # no ads in Q2: the period is still there
        (date(2016, 4, 1), "kubernetes", 0, 0),
        (date(2016, 7, 1), "python", 0, 1),  # a4
        (date(2016, 7, 1), "kubernetes", 0, 1),
        (date(2016, 10, 1), "python", 0, 0),
        (date(2016, 10, 1), "kubernetes", 0, 0),
    ]


def test_an_ad_in_two_counties_counts_in_each(con):
    march = date(2016, 3, 1)  # the range is in months: Q1 is January to March
    stockholm = db.trends(con, {"kubernetes": ["kubernetes"]}, Q1, march, "quarter", db.Filters(region="01"))
    west = db.trends(con, {"kubernetes": ["kubernetes"]}, Q1, march, "quarter", db.Filters(region="14"))
    assert stockholm == [(Q1, "kubernetes", 1, 2)]  # a1, a2
    assert west == [(Q1, "kubernetes", 1, 2)]  # a2, a3


def test_layer_counts_and_unknown_seniority(con):
    counts = db.layer_counts(
        con, {"python": ["python"], "terraform": ["terraform"]}, Q1, date(2021, 3, 1), db.Filters()
    )
    assert counts == {
        "python": {"jobtech_tags": 2, "dictionary": 3, "either": 3},
        "terraform": {"jobtech_tags": 0, "dictionary": 2, "either": 2},  # a5, a6
    }
    share = db.unknown_seniority_share(con, Q1, Q4, db.Filters(seniority="junior"))
    assert share == 0.5  # a3, a4 of a1-a4: the seniority filter itself is ignored


def test_resolver(con):
    r = Resolver(con)
    assert r.resolve("K8S", "skill").match["id"] == "kubernetes"
    typo = r.resolve("kuberentes", "skill")
    assert typo.match is None and typo.candidates[0]["id"] == "kubernetes"
    assert r.resolve("pyth", "skill").match is None  # skills never resolve on part of a name
    assert r.resolve("Stockholm", "region").match["id"] == "01"
    assert r.resolve("Gothenburg", "region").match["id"] == "14"
    assert r.resolve("otaland", "region").match is None  # inside a word, like "Norrland" in Västernorrland
    assert r.resolve("2512", "occupation").match["kind"] == "occupation_group"
    assert r.resolve("data scientist", "occupation").match["id"] == "occ_ds"
    assert r.resolve("bemanning", "industry").match["id"] == "78"
    assert r.resolve("acme", "employer").match == {"names": ["Acme AB", "Acme Sweden AB"], "ads": 3}
    assert r.resolve("ab", "employer").match is None  # too short to match on


def test_a_category_counts_an_ad_once(con):
    devops = {"devops": ["kubernetes", "terraform"], "kubernetes": ["kubernetes"]}
    rows = db.trends(con, devops, date(2021, 1, 1), date(2021, 3, 1), "quarter", db.Filters())
    assert rows == [
        (date(2021, 1, 1), "devops", 2, 2),  # a5 (Kubernetes and Terraform) and a6 (Terraform): 2 ads, not 3 hits
        (date(2021, 1, 1), "kubernetes", 1, 2),
    ]
    r = Resolver(con)
    assert r.resolve("DevOps", "category").match["skills"] == ["Kubernetes", "Terraform"]
    assert r.members["devops"] == ["kubernetes", "terraform"]
    assert r.resolve("dev", "category").match is None  # no partial matches, as for skills
