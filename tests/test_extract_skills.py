import pytest

from se_jobmarket_mcp.pipeline.extract_skills import Matcher, load_dictionary, terms

SKILLS = load_dictionary()["skills"]
MATCHER = Matcher(SKILLS)


def found(text: str) -> set[str]:
    return set(MATCHER.find(text))


def test_dictionary_ids_are_unique_and_terms_unambiguous():
    ids = [s["id"] for s in SKILLS]
    assert len(ids) == len(set(ids))
    terms(SKILLS)  # raises if a term belongs to two skills


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Vi söker en Pythonutvecklare", {"python"}),  # Swedish compound
        ("erfarenhet av maskininlärningen", {"machine_learning"}),  # definite ending
        ("Java och JavaScript", {"java", "javascript"}),
        ("Javascriptutvecklare", {"javascript"}),  # not Java
        ("C/C++ och C#", {"c", "cpp", "csharp"}),
        ("Du har C-körkort", set()),  # driving licence, not C
        ("Arbete inom R&D", set()),  # not R
        ("Kunskap i R och Go", {"r", "go"}),
        ("let's go there", set()),  # lowercase go is a verb
        ("Apache Spark eller Spark", {"spark"}),
        ("a spark of joy", set()),
        (".NET-utvecklare", {"dotnet"}),
        ("Erfarenhet av ASP.NET", {"dotnet"}),
        ("MCP server och Model Context Protocol", {"mcp"}),
        ("MCP-certifierad", set()),  # MCP alone also meant Microsoft Certified Professional
        ("Scalable systems", set()),  # not Scala
    ],
)
def test_matcher_boundaries(text, expected):
    assert found(text) == expected


def test_matcher_returns_the_matched_text():
    assert MATCHER.find("Pythonutvecklare") == {"python": "pythonutvecklare"}


def test_tag_lookup_skips_exact_terms():
    loose, exact = terms(SKILLS)
    assert loose["python"] == "python"
    assert "can" not in loose and exact["CAN"] == "can_bus"  # tag label "Can" is usually the verb


def test_matcher_without_exact_terms_matches_nothing_extra():
    m = Matcher([{"id": "python", "name": "Python", "category": "language"}])
    assert m.find("Python , Go .") == {"python": "python"}  # " , " once matched an empty exact pattern
