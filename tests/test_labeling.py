import pytest
from labeling import ad_file, parse


def filled(**front) -> str:
    md = ad_file(0, "123", 2025, "sv", "Data Engineer", "Ad text --- with a dash line")
    for key, value in front.items():
        md = md.replace(f"\n{key}:", f"\n{key}: {value}  #", 1)
    return md


def test_parse_reads_the_filled_template():
    md = filled(seniority="junior", languages_required="[Swedish]", languages_merit="[]")
    md = md.replace("skills:\n  -\n", "skills:\n  - Python\n  - ' SQL '\n  -\n")
    assert parse(md) == {
        "source_id": "123",
        "split": "dev",
        "seniority": "junior",
        "languages_required": ["swedish"],
        "languages_merit": [],
        "skills": ["Python", "SQL"],
    }


def test_parse_keeps_unknown_languages():
    labels = parse(filled(seniority="unknown"))
    assert labels["languages_required"] == labels["languages_merit"] == "unknown"
    assert labels["skills"] == []


@pytest.mark.parametrize(
    "front",
    [
        {"seniority": "medior"},
        {"seniority": "mid", "languages_required": "[swedish]"},  # merit left unknown: both or neither
        {"seniority": "mid", "languages_required": "swedish", "languages_merit": "[]"},  # not a list
    ],
)
def test_parse_rejects_invalid_labels(front):
    with pytest.raises(ValueError):
        parse(filled(**front))
