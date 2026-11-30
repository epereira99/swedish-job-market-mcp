"""The MCP server end to end, through an in-process MCP client, on the fixture database (tests/conftest.py)."""

import pytest
from mcp import Client

from se_jobmarket_mcp.server import create_server

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client(fixture_db):
    async with Client(create_server(fixture_db)) as c:
        yield c


async def call(client, tool, **arguments):
    result = await client.call_tool(tool, arguments)
    return result.content[0].text if result.is_error else result.structured_content


async def test_lists_tools_resource_and_prompt(client):
    assert {t.name for t in (await client.list_tools()).tools} == {"skill_trends", "resolve_terms", "list_dimensions"}
    text = (await client.read_resource("jobmarket://methodology")).contents[0].text
    assert "Platsbanken under-represents" in text and "data_as_of 2021-03-15" in text
    prompt = await client.get_prompt("market_brief", {"role": "data scientist", "region": "Göteborg"})
    assert "skill_trends" in prompt.messages[0].content.text


async def test_skill_trends_shares_and_warnings(client):
    out = await call(client, "skill_trends", skills=["Python", "k8s", "kuberentes"], from_month="2016", to_month="2016")
    assert [s["id"] for s in out["skills"]] == ["python", "kubernetes"]
    assert out["series"][0] == {
        "period": "2016-Q1",
        "total_ads": 3,
        "skills": {
            "Python": {"ads_with_skill": 2, "share": 0.6667},
            "Kubernetes": {"ads_with_skill": 1, "share": 0.3333},
        },
    }
    assert out["series"][1]["skills"]["Python"]["share"] is None  # 2016-Q2 has no ads
    assert out["found_by"]["Python"] == {"jobtech_tags": 1, "dictionary": 2, "either": 2}
    warnings = " ".join(out["warnings"])
    assert "Did you mean: 'Kubernetes'? It was left out." in warnings
    assert "No ads match the filters in 2016-Q2, 2016-Q4" in warnings
    assert "Fewer than 30 ads in 2016-Q1, 2016-Q3" in warnings
    assert "partial" not in warnings  # the range ends before the data does


async def test_filters_are_resolved_and_reported(client):
    out = await call(client, "skill_trends", skills=["python"], region="Stockholm", employer="acme", granularity="year")
    assert out["filters"]["region"]["name"] == "Stockholms län"
    assert out["filters"]["employer"]["names"] == ["Acme AB", "Acme Sweden AB"]
    by_year = {r["period"]: (r["skills"]["Python"]["ads_with_skill"], r["total_ads"]) for r in out["series"]}
    assert by_year["2016"] == (1, 1) and by_year["2021"] == (1, 1)  # a1; a5 (a3 is Acme but in county 14)
    assert "The last period is partial: the data runs to 2021-03-15." in out["warnings"]


async def test_industry_and_seniority_warnings(client):
    out = await call(client, "skill_trends", skills=["terraform"], industry="78", seniority="junior")
    warnings = " ".join(out["warnings"])
    assert "only known for ads from 2021 on" in warnings
    assert "unknown seniority" not in warnings  # the one ad in SNI 78 (a6) has a seniority
    out = await call(client, "skill_trends", skills=["python"], seniority="junior", to_month="2016-12")
    assert "50% of the ads matching the other filters have unknown seniority" in " ".join(out["warnings"])


async def test_errors_an_llm_can_act_on(client):
    assert "Unknown skill 'kuberentes'. Did you mean: 'Kubernetes'?" in await call(
        client, "skill_trends", skills=["kuberentes"]
    )
    assert "Unknown region 'Narnia'" in await call(client, "skill_trends", skills=["python"], region="Narnia")
    assert "No employer name contains 'Initech'" in await call(
        client, "skill_trends", skills=["python"], employer="Initech"
    )
    assert "not YYYY-MM or YYYY" in await call(client, "skill_trends", skills=["python"], from_month="March 2020")
    assert "from_month is after to_month" in await call(
        client, "skill_trends", skills=["python"], from_month="2021", to_month="2016"
    )


async def test_helpers(client):
    out = await call(client, "resolve_terms", terms=["k8s", "kubernets"], kind="skill")
    assert out["results"][0]["match"]["id"] == "kubernetes"
    assert out["results"][1]["match"] is None and out["results"][1]["candidates"][0]["id"] == "kubernetes"
    skills = await call(client, "list_dimensions", kind="skills")
    assert [(s["id"], s["ads"]) for s in skills["items"]] == [("kubernetes", 2), ("python", 3), ("terraform", 2)]
    assert [i["id"] for i in (await call(client, "list_dimensions", kind="industries", query="data"))["items"]] == [
        "62"
    ]


async def test_categories(client):
    out = await call(
        client, "skill_trends", skills=["k8s"], categories=["devops"], from_month="2021-01", to_month="2021-03"
    )
    assert out["series"][0]["skills"] == {
        "Kubernetes": {"ads_with_skill": 1, "share": 0.5},
        "devops (category)": {"ads_with_skill": 2, "share": 1.0},  # a5 and a6, each once
    }
    assert out["categories"][0]["skills"] == ["Kubernetes", "Terraform"]
    assert out["found_by"]["devops (category)"]["either"] == 2
    assert "Give at least one skill or category" in await call(client, "skill_trends")
    assert "At most 5 skills and categories per call (got 6)" in await call(
        client, "skill_trends", skills=["python", "k8s", "terraform"], categories=["devops", "language", "llm"]
    )
    assert "Unknown category 'devop'. Did you mean: 'devops'?" in await call(
        client, "skill_trends", categories=["devop"]
    )
    items = (await call(client, "list_dimensions", kind="categories"))["items"]
    assert [(c["id"], c["ads"]) for c in items] == [("devops", 3), ("language", 3)]  # a2, a5, a6; a1, a3, a5


async def test_forgiving_argument_shapes_and_english_names(client):
    out = await call(
        client,
        "skill_trends",
        skills="python",
        region=["Stockholm"],
        occupation="software developers",
        industry="IT consultancies",
        granularity="year",
    )
    assert out["skills"][0]["id"] == "python" and out["filters"]["region"]["id"] == "01"
    assert out["filters"]["occupation"]["ssyk"] == "2512" and out["filters"]["industry"]["id"] == "62"
    assert (await call(client, "resolve_terms", terms=["staffing agencies"], kind="industry"))["results"][0]["match"][
        "id"
    ] == "78"
    assert "One region per call" in await call(client, "skill_trends", skills=["python"], region=["01", "14"])
    unknown = await call(client, "skill_trends", skills=["python"], industry="xyz")
    assert "The most common: 62 Dataprogrammering" in unknown and "list_dimensions(kind='industries')" in unknown


async def test_seniority_words_and_employer_names_warning(client):
    out = await call(client, "skill_trends", skills=["python"], seniority="entry level", employer="acme")
    assert out["filters"]["seniority"] == "junior"
    assert any("matched 2 employer names (Acme AB, Acme Sweden AB)" in w for w in out["warnings"])
    lead = (await call(client, "resolve_terms", terms=["lead"], kind="seniority"))["results"][0]["match"]
    assert lead["id"] == "senior"  # the fixture has no student ads, so "thesis" has nothing to resolve to
    levels = (await call(client, "list_dimensions", kind="seniority"))["items"]
    assert {e["id"]: e["ads"] for e in levels} == {"junior": 2, "senior": 2, "unknown": 2}
