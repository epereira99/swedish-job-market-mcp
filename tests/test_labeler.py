from labeler import adjudication_items, agreement, candidates, same_text, to_labels, with_adjudication

from se_jobmarket_mcp.pipeline.extract_skills import Matcher, load_dictionary

AD = "Vi söker en Pythonutvecklare.\nKrav: erfarenhet av  Kubernetes och flytande svenska. RVN’s SIAM."


def output(**overrides) -> dict:
    base = {
        "skills": [{"skill": "Pythonutvecklare", "quote": "söker en Pythonutvecklare", "canonical": "Python"}],
        "languages_stated": True,
        "languages_required": ["Swedish"],
        "languages_merit": [],
        "seniority": "unknown",
        "seniority_quote": "",
    }
    return base | overrides


def test_quote_check_drops_invented_or_unsupported_skills():
    skills = [
        {
            "skill": "Kubernetes",
            "quote": "erfarenhet av Kubernetes",
            "canonical": "Kubernetes",
        },  # spacing differs: kept
        {"skill": "Docker", "quote": "erfarenhet av Docker", "canonical": "Docker"},  # quote not in the ad
        {"skill": "Terraform", "quote": "erfarenhet av Kubernetes", "canonical": "Terraform"},  # skill not in its quote
        {"skill": "kubernetes", "quote": "av Kubernetes och", "canonical": "Kubernetes"},  # duplicate
        {"skill": "SIAM", "quote": "RVN's SIAM", "canonical": "SIAM"},  # straight quote for the ad's curly one: kept
    ]
    labels, dropped = to_labels(output(skills=skills), AD)
    assert [s["skill"] for s in labels["skills"]] == ["Kubernetes", "SIAM"]
    assert dropped == 2


def test_languages_unknown_when_not_stated_else_normalized_lists():
    labels, _ = to_labels(output(), AD)
    assert (labels["languages_required"], labels["languages_merit"]) == (["swedish"], [])
    labels, _ = to_labels(output(languages_stated=False, languages_required=["swedish"]), AD)
    assert labels["languages_required"] == labels["languages_merit"] == "unknown"


def test_same_text_tolerates_spacing_inflection_and_longer_forms_only():
    assert same_text("VisualStudio", "Visual Studio")
    assert same_text("riskanalyser", "riskanalys")
    assert same_text("konsekvensbedömningar (DPIA)", "DPIA")
    assert not same_text("C", "C++")
    assert not same_text("IP", "IPv6")  # short words must be equal
    assert not same_text("signalprocessorlösningar", "signal processing")


def test_agreement_matches_by_dictionary_skill_or_same_text():
    human = [
        {
            "source_id": "1",
            "seniority": "junior",
            "languages_required": ["swedish"],
            "languages_merit": [],
            "skills": ["Python", "Kubernetes", "elektronik", "unit testing"],
        }
    ]
    machine = {
        "1": {
            "seniority": "junior",
            "languages_required": ["swedish"],
            "languages_merit": [],
            "skills": [
                {"skill": "Pythonutvecklare", "canonical": "Python"},  # dictionary
                {"skill": "Elektronik.", "canonical": "electronics"},  # same text as the human label
                {"skill": "enhetstester", "canonical": "unit testing"},  # canonical matches the human label
                {"skill": "Docker", "canonical": "Docker"},
            ],
        }
    }
    score = agreement(machine, human, Matcher(load_dictionary()["skills"]))
    assert score["precision"] == 3 / 4
    assert score["recall"] == 3 / 4
    assert score["seniority_accuracy"] == score["languages_accuracy"] == 1.0


def test_candidates_group_unmapped_skills_by_canonical_name():
    machine = {
        "1": {
            "skills": [
                {"skill": "kvantdatorer", "canonical": "quantum computing"},
                {"skill": "Python", "canonical": "Python"},
            ]
        },
        "2": {"skills": [{"skill": "quantum computing", "canonical": "Quantum computing"}]},
    }
    rows = candidates(machine, Matcher(load_dictionary()["skills"]))
    assert [(c, n) for c, n, _ in rows] == [("quantum computing", 2)]
    assert set(rows[0][2]) == {"kvantdatorer", "quantum computing"}


def test_same_canonical_skill_under_two_wordings_is_kept_once():
    skills = [
        {"skill": "Pythonutvecklare", "quote": "söker en Pythonutvecklare", "canonical": "Python"},
        {"skill": "Python", "quote": "en Python", "canonical": "python"},
    ]
    labels, dropped = to_labels(output(skills=skills), AD)
    assert [s["skill"] for s in labels["skills"]] == ["Pythonutvecklare"] and dropped == 0


def test_adjudication_lists_each_model_only_skill_once_and_accepted_ones_join_the_reference():
    matcher = Matcher(load_dictionary()["skills"])
    human = [
        {"source_id": "1", "skills": ["Python"], "seniority": "mid", "languages_required": [], "languages_merit": []}
    ]
    a = {
        "1": {
            "skills": [
                {"skill": "Python", "canonical": "Python", "quote": "q"},
                {"skill": "kvantdatorer", "canonical": "quantum computing", "quote": "q"},
                {"skill": "3D engines", "canonical": "3D game engines", "quote": "q"},  # b names it differently
            ]
        }
    }
    b = {
        "1": {
            "skills": [
                {"skill": "quantum computing", "canonical": "Quantum computing", "quote": "q"},
                {"skill": "3D engines", "canonical": "3D engine", "quote": "q"},
                {"skill": "kvantdatorer", "canonical": "qubit hardware", "quote": "q"},  # same ad wording as a's
            ]
        }
    }
    items = adjudication_items([a, b], human, matcher)
    assert [c["skill"] for c in items[0]["candidates"]] == ["quantum computing", "3D game engines"]
    assert [c["valid"] for c in items[0]["candidates"]] == [None, None]
    decisions = [{"source_id": "1", "accepted": ["quantum computing"], "rejected": ["3D engines"]}]
    again = adjudication_items([a, b], human, matcher, decisions)  # earlier decisions are filled in
    assert [c["valid"] for c in again[0]["candidates"]] == ["y", "n"]
    assert again[0]["your_labels"] == [{"skill": "Python", "valid": "y"}]
    adjudicated = with_adjudication(human, decisions)
    assert adjudicated[0]["skills"] == ["Python", "quantum computing"]
    dropped = with_adjudication(human, [decisions[0] | {"human_rejected": ["Python"]}])
    assert dropped[0]["skills"] == ["quantum computing"]  # the human's own rejected label leaves the reference


def test_vote_keeps_skills_most_models_found_and_majority_seniority():
    from labeler import vote

    def ad(skills, seniority, required):
        return {
            "1": {
                "skills": [{"skill": s, "canonical": s} for s in skills],
                "seniority": seniority,
                "languages_required": required,
                "languages_merit": [],
            }
        }

    machines = [
        ad(["Python", "quantum computing"], "junior", ["swedish"]),
        ad(["Pythonutvecklare", "Docker"], "mid", "unknown"),
        ad(["Quantum computing"], "mid", ["swedish"]),
    ]
    two = vote(machines, 2, Matcher(load_dictionary()["skills"]))["1"]
    assert [s["skill"] for s in two["skills"]] == ["Python", "quantum computing"]
    assert (two["seniority"], two["languages_required"]) == ("mid", ["swedish"])


def test_decisions_add_up_over_rounds_and_remember_the_ads_wording():
    from labeler import _prior, collect, merge_decisions

    def review(*candidates):
        cands = [{"skill": s, "as_written": w, "quote": "q", "valid": v} for s, w, v in candidates]
        return [{"source_id": "1", "your_labels": [{"skill": "Python", "valid": "y"}], "candidates": cands}]

    round1 = collect(review(("crisis management", "krisberedskap", "y"), ("pricing", "pricing", "n")))
    round2 = collect(review(("pricing", "pricing", "y")))  # changed mind on pricing; crisis management not shown
    merged = merge_decisions(round1, round2)
    assert merged[0]["accepted"] == ["crisis management", "pricing"] and merged[0]["rejected"] == []
    renamed = {"skill": "krisberedskap", "canonical": "crisis preparedness"}  # a later run names it differently
    assert _prior(renamed, set(), merged[0], Matcher(load_dictionary()["skills"])) == "y"


def test_machine_labels_map_through_wording_or_canonical_and_r_all_is_corrected():
    from extraction_eval import P_OUTSIDE, gold, score

    matcher = Matcher(load_dictionary()["skills"])
    labels = [
        {
            "source_id": "1",
            "skills": [
                {"skill": "vision", "canonical": "computer vision"},  # maps through the canonical name
                {"skill": "Pythonutvecklare", "canonical": "Python"},
                {"skill": "kvantdatorer", "canonical": "quantum computing"},  # outside the dictionary
            ],
        }
    ]
    skills, outside = gold(labels, matcher)
    assert skills["1"] == {"computer_vision", "python"} and len(outside["1"]) == 1
    sc = score({"1": {"python"}}, skills, outside)
    assert sc["recall_all"] == 1 / 3 and sc["recall_all_corrected"] == 1 / (2 + P_OUTSIDE)
