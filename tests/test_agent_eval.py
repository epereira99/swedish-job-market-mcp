"""The agent eval's scoring (evals/agent_eval.py): what counts as a traced number and a met argument."""

from agent_eval import check_args, check_tools, numbers_in, untraced

TRENDS = {
    "skills": [{"id": "kubernetes", "name": "Kubernetes"}],
    "categories": [],
    "filters": {"region": {"id": "01", "name": "Stockholms län"}, "seniority": "junior"},
    "from_month": "2019-01",
    "to_month": "2026-11",
    "granularity": "year",
    "series": [
        {"period": "2019", "total_ads": 16253, "skills": {"Kubernetes": {"ads_with_skill": 554, "share": 0.0341}}},
        {"period": "2025", "total_ads": 12751, "skills": {"Kubernetes": {"ads_with_skill": 1067, "share": 0.0837}}},
    ],
    "warnings": ["41% of the ads matching the other filters have unknown seniority and are not counted."],
}
CALLS = [{"tool": "skill_trends", "args": {}, "error": False, "result": TRENDS}]


def test_numbers_in_skips_years_dates_and_small_counts():
    text = "In 2025 (Q3 2025, data to 2026-11-18) 3 skills: 8.4% of 12,751 ads, 12 751 ads, 8,4 % and 2.5x."
    assert [(v, d, u) for v, d, u, *_ in numbers_in(text)] == [
        (8.4, 1, "%"),
        (12751.0, 0, ""),
        (12751.0, 0, ""),
        (8.4, 1, "%"),  # Swedish decimal comma
        (2.5, 1, "x"),
    ]


def test_untraced_accepts_rounded_shares_counts_warnings_and_changes():
    answer = (
        "Kubernetes rose from 3.4% (554 of 16,253 ads) in 2019 to 8.37% in 2025, about 8% now: +5.0 pp, 2.5x. "
        "41% of ads have unknown seniority."
    )
    assert untraced(answer, CALLS) == []


def test_untraced_flags_invented_numbers():
    assert untraced("Kubernetes is in 9.6% of ads, up 7 pp, 120,000 jobs.", CALLS) == ["9.6%", "7 pp", "120,000"]
    assert untraced("A change must be marked: 5.0% more.", CALLS) == ["5.0%"]  # 8.37 - 3.41, but not marked pp


def test_check_args_and_tools():
    assert check_tools({"tools": ["skill_trends"]}, CALLS) and check_tools({"tools": "any"}, [])
    assert not check_tools({"tools": ["skill_trends"]}, [{"tool": "skill_trends", "error": True, "result": None}])
    ok = {"tools": ["skill_trends"], "skills": ["kubernetes"], "region": "01", "seniority": "junior", "from": "2019-01"}
    assert check_args(ok, CALLS) == []
    wrong = {"tools": ["skill_trends"], "skills": ["docker"], "region": "14", "granularity": "month", "from": "2016-01"}
    assert check_args(wrong, CALLS) == ["skill docker", "region 14", "granularity month", "from 2016-01"]
    assert check_args({"tools": ["skill_trends"], "seniority": ["junior", "senior"]}, CALLS) == ["seniority senior"]


def test_untraced_accepts_sums_list_lengths_thin_spaces_and_approximations():
    answer = (
        "Over 2019-2025, 0.0837 / 0.0341 = 2.45; the 1 skill… Data to 27 Nov 2026, ~16 k ads in 2019. "
        "From 3.4% the share rose roughly 2.5‑fold; 16 253 ads in 2019."
    )
    assert untraced(answer, CALLS) == []
    assert untraced("It covers about 70% of the quarter and rose 1.5 points.", CALLS) == ["70%", "1.5"]


def test_untraced_sums_quarters_into_years_only():
    quarters = {
        "skills": [],
        "filters": {},
        "granularity": "quarter",
        "from_month": "2022-01",
        "to_month": "2022-12",
        "series": [
            {"period": f"2022-Q{q}", "total_ads": t, "skills": {"LLM": {"ads_with_skill": h, "share": round(h / t, 4)}}}
            for q, (h, t) in enumerate([(5, 6550), (6, 6000), (5, 5500), (6, 5245)], start=1)
        ],
    }
    calls = [{"tool": "skill_trends", "error": False, "result": quarters}]
    assert untraced("In 2022, 22 of 23,295 ads (0.09%).", calls) == []  # the four quarters added up
    assert untraced("In Q1-Q2, 11 of 12,550 ads.", calls) == ["12,550"]  # a run that is not a calendar group


def test_quoted_arithmetic_is_exact_but_approximate_wording_is_not_a_free_pass():
    answer = "Kubernetes went from 3.41% to 8.37%; it covers ~70% of the quarter."
    assert untraced(answer, CALLS) == ["70%"]  # 8.37 / 3.41 = 245%: no exact quoted arithmetic gives 70


def test_swedish_decimals_and_whole_range_shares():
    assert [v for v, *_ in numbers_in("andelen 0,034 och 0,084")] == [0.034, 0.084]
    assert untraced("Over the whole period 1,621 of 29,004 ads (5.6%).", CALLS) == []
