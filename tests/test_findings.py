"""The comparison rules behind the findings (notebooks/findings.py)."""

import findings as fi
import pytest

from se_jobmarket_mcp import query as db


@pytest.fixture
def con(fixture_db):
    return db.connect(fixture_db)


def test_wilson_matches_the_textbook_value():
    assert fi.wilson(10, 100) == pytest.approx((0.0552, 0.1744), abs=1e-4)


def test_direction_needs_separate_intervals_and_enough_ads():
    assert fi.direction((10, 1000), (50, 1000)) == 1
    assert fi.direction((50, 1000), (10, 1000)) == -1
    assert fi.direction((10, 100), (12, 100)) == 0
    assert fi.direction((0, 29), (29, 29)) == 0  # under 30 ads


def test_counts_stop_in_september_and_follow_filters(con):
    python = {"python": ["python"]}
    assert fi.counts(con, python, range(2016, 2017)) == {"python": (2, 4)}
    assert fi.Group(range(2016, 2017), region="14").counts(con, python) == {"python": (1, 2)}
    assert fi.Group(range(2016, 2017)).counts(con, python, employers=("Acme AB",)) == {"python": (2, 2)}


def test_top_employer_and_skills_per_ad(con):
    both = (fi.Group(range(2016, 2017)), fi.Group(range(2021, 2022)))
    assert fi.top_employer(con, ["python"], both) == "Acme AB"
    assert fi.top_employer(con, ["nothing"], both) is None
    assert fi.skills_per_ad(con, range(2016, 2017)) == 3 / 4
    assert fi.skills_per_ad(con, range(2021, 2022)) == 2


def test_junior_helpers(con):
    groups = fi.Group(range(2016, 2017)), fi.Group(range(2021, 2022))
    assert fi.top_junior_employer(con, groups) == "Acme AB"
    assert fi.junior_outside(con, "62", range(2021, 2022)) == {2021: (1, 1)}
    assert fi.junior_outside(con, "78", range(2016, 2022)) == {2021: (0, 1)}


@pytest.mark.parametrize(
    ("base", "top", "devs", "verdict"),
    [
        (((10, 1000), (90, 1000)), ((0, 10), (10, 10)), ((5, 500), (50, 500)), "up"),
        (((90, 1000), (10, 1000)), ((0, 10), (0, 10)), ((50, 500), (5, 500)), "down"),
        (((10, 1000), (12, 1000)), ((0, 0), (0, 0)), ((5, 500), (50, 500)), "unclear"),
        (((10, 1000), (90, 1000)), ((0, 10), (80, 90)), ((5, 500), (50, 500)), "not without the top employer"),
        (((10, 1000), (90, 1000)), ((0, 10), (10, 10)), ((5, 500), (6, 500)), "not among developers"),
    ],
)
def test_compare_applies_both_checks(monkeypatch, base, top, devs, verdict):
    def fake(self, con, series, employers=None, occupation=None):
        side = 0 if self.years[0] == 2016 else 1
        return {"k": (top if employers else devs if occupation else base)[side]}

    monkeypatch.setattr(fi.Group, "counts", fake)
    monkeypatch.setattr(fi, "top_employer", lambda *a: "Big AB")
    a, b = fi.Group(range(2016, 2019)), fi.Group(range(2024, 2027))
    assert fi.compare(None, "k", ["k"], a, b, "grp_dev").verdict == verdict
