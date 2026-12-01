# Swedish Job Market MCP

<!-- mcp-name: io.github.epereira99/swedish-job-market-mcp -->

[![CI](https://github.com/epereira99/swedish-job-market-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/epereira99/swedish-job-market-mcp/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/se-jobmarket-mcp)](https://pypi.org/project/se-jobmarket-mcp/)

An MCP server that lets AI assistants (Claude, ChatGPT, Copilot, Cursor) answer questions about skill demand in the
Swedish tech job market from real data.

> **You:** How has demand for Kubernetes in Stockholm changed?
>
> **Assistant, using `skill_trends`:** 6.7% of Data/IT ads in Stockholm county named it in 2024, 8.0% in 2025 and 8.4%
> in 2026 (to 30 November).

It analyses **400,000+ Data/IT job ads** from Arbetsförmedlingen's open data, January 2016 to today, refreshed weekly.
Other tools search job ads; this one reports **trends**: the share of ads naming a skill, by month, quarter or year,
sliced by county, occupation, employer, industry and seniority. Every number is a deterministic SQL query. The server
never calls an LLM.

## Install

Runs locally over stdio with [uv](https://docs.astral.sh/uv/). The data file (about 70 MB) is downloaded on first run,
checked against its checksum and cached in `~/.cache/se-jobmarket-mcp`.

**Claude Desktop** (`claude_desktop_config.json`), **Cursor** and most other clients:

```json
{
  "mcpServers": {
    "swedish-job-market": {
      "command": "uvx",
      "args": ["se-jobmarket-mcp"]
    }
  }
}
```

**Claude Code:** `claude mcp add swedish-job-market -- uvx se-jobmarket-mcp`

**Hosted, nothing to install** (Streamable HTTP, no key, rate-limited per IP), for clients that take a server URL:
`https://se-jobmarket-mcp-733dajaipa-ma.a.run.app/mcp`

Options (environment variables): `SE_JOBMARKET_NO_UPDATE=1` skips the daily check for newer data;
`SE_JOBMARKET_DB=<path>` serves a local file instead.

## What it offers

| | |
|---|---|
| `skill_trends` | Share of ads naming 1-5 skills or skill categories per period, with filters, sample sizes and warnings |
| `resolve_terms` | Free text to canonical skills, counties, occupations, industries and employers (`k8s` → Kubernetes) |
| `list_dimensions` | Browse the 453 skills, categories, counties, occupations, industries and seniority levels |
| `jobmarket://methodology` | Data dictionary, how skills and seniority are extracted, known biases and limits |
| `market_brief` prompt | A short skills brief for a role and region |

## Findings

Shares of ads, January-September of each year unless stated. Method, full tables and caveats: [findings notebook](https://github.com/epereira99/swedish-job-market-mcp/blob/main/notebooks/findings.ipynb).

**LLM and agent skills were in 8.4% of Stockholm county's ads in July-September 2026, and 4.3% in the rest of Sweden. Three
years earlier it was 0.4% in both.** Over January-September 2026 they were in 4.8% of all ads: about 6.5% for developers
and architects, 1-3% in support, operations and administration.

![LLM and agent skills per quarter](https://raw.githubusercontent.com/epereira99/swedish-job-market-mcp/main/docs/img/llm_skills.png)

**The official skill tags miss much of this.** JobTech's tags never find 32 of 213 common skills, including DevOps, large
language models, Databricks and Snowflake. This server adds a curated dictionary, partly built to fill those gaps.

![Common skills the official tags never find](https://raw.githubusercontent.com/epereira99/swedish-job-market-mcp/main/docs/img/missing_from_tags.png)

**The junior share of ads fell from 32% (2016-18) to 12% (2024-26), but much of that is staffing agencies.** From 2021
to 2026 agencies went from 36% to 17% junior; all other employers from 10.5% to 7.9%. Agencies cannot be
separated before 2021, and over 40% of ads state no clear seniority, so trust the direction more than the size.

![Junior share of ads](https://raw.githubusercontent.com/epereira99/swedish-job-market-mcp/main/docs/img/junior_share.png)

Also: [cloud, security and AI rose while JavaScript, Linux, Java and .NET fell](https://github.com/epereira99/swedish-job-market-mcp/blob/main/docs/img/skills_up_down.png),
and [embedded skills are in 26% of Västra Götaland's ads against 8% of Stockholm's](https://github.com/epereira99/swedish-job-market-mcp/blob/main/docs/img/counties.png).

## How it works

```mermaid
flowchart LR
  A[JobTech archive<br/>2016 onwards] --> P
  B[JobTech APIs<br/>newest ads] --> P
  subgraph P[Weekly pipeline, GitHub Actions]
    direction TB
    P1[Filter Data/IT,<br/>drop contact data] --> P2[Remove reposts] --> P3[Skills: JobTech tags<br/>+ dictionary] --> P4[Seniority rules,<br/>industry from SCB] --> P5[Validate]
  end
  P --> G[(Versioned DuckDB file,<br/>Cloud Storage)]
  G --> C[Cloud Run<br/>Streamable HTTP]
  G --> U[uvx<br/>stdio, local]
  C --> M[AI assistants]
  U --> M
```

- **Skills** come from JobTech's own tags plus a curated dictionary of 453 skills with Swedish and English aliases.
- **Seniority** comes from rules on the title and text, **industry** from SCB's company register (2021 onwards).
- **Reposts count once** (same employer, headline and month).
- **Every refresh is validated** before it goes live, and each deployment is pinned to one data version.
- **Infrastructure** is in Terraform on Google Cloud, with keyless CI/CD.

## Accuracy

**The dictionary finds many more skills, with about the same precision.** Together with JobTech's tags it finds 92% of the
mentions of the 453 skills it covers; the tags alone find at most 71%. Of the skills it reports, 82% are correct, against
80-85% for the tags alone.

**What it misses:** ads also name skills that are not in the dictionary. Counting those too, it finds about 7 in 10.

**Seniority** labels match the reference in 86% of ads.

All measured on 1,012 ads labelled by an LLM, itself checked against 40 ads labelled by hand (95% precision on
dictionary skills).

**With AI assistants:** on 40 test questions, four models picked the right tool in 98-100% of cases and the right arguments
in 95-100%. Reading every number an automatic check flagged found rounding, but no wrong figures.

Details: [evaluation results](https://github.com/epereira99/swedish-job-market-mcp/blob/main/evals/results.md).

## Limitations

- **Not every tech job is posted on Platsbanken,** and we found no reliable current figure for the share that is. Read
  shares and trends, not market size.
- **A match is a mention, not always a requirement.** "GDPR" is mostly in recruitment text ("no applications by e-mail due
  to GDPR"), and "AI" is sometimes only in the company description.
- **Only dictionary skills are counted,** and the newest tools are the likeliest to be missing.
- **Seniority is unknown for 44% of ads.** Industry exists only from 2021 and can shift as SCB's register changes.
- **The last two months can miss a few ads.**

## Data and licence

Job ads: [JobTech / Arbetsförmedlingen](https://jobtechdev.se) (CC0). Employer industry: Statistics Sweden (SCB), company
register. The served file holds codes, employer names, labels and skill hits only: no ad text and no contact details.
Code: [MIT](https://github.com/epereira99/swedish-job-market-mcp/blob/main/LICENSE).
