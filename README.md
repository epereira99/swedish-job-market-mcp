# Swedish Job Market MCP

<!-- mcp-name: io.github.epereira99/swedish-job-market-mcp -->

An MCP server that lets AI assistants (Claude, ChatGPT, Copilot, Cursor) answer questions about skill demand in the
Swedish tech job market from real data, for example *"How has demand for Kubernetes in Stockholm changed since 2019?"*

It analyses 441,000 Data/IT job ads from Arbetsförmedlingen (JobTech open data, CC0), January 2016 to today, refreshed
weekly. It reports trends, not listings: the **share** of ads that ask for a skill, by month, quarter or year, sliced by
county, occupation, employer, industry and seniority.

> Full write-up (findings, architecture, evaluation results) is coming. Until then, see the methodology resource
> below and [docs/DECISIONS.md](https://github.com/epereira99/swedish-job-market-mcp/blob/main/docs/DECISIONS.md).

## Install

Runs locally over stdio with [uv](https://docs.astral.sh/uv/). The data file (~100 MB) is downloaded on first run,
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
| `skill_trends` | Share of ads naming 1–5 skills or skill categories per period, with filters, sample sizes and warnings |
| `resolve_terms` | Free text to canonical skills, counties, occupations, industries and employers (`k8s` → Kubernetes) |
| `list_dimensions` | Browse the 453 skills, categories, counties, occupations, industries and seniority levels |
| `jobmarket://methodology` | Data dictionary, how skills and seniority are extracted, known biases and limits |
| `market_brief` prompt | A short skills brief for a role and region |

Every number comes from a deterministic SQL query over the served data; the server never calls an LLM.

## Limits

The data covers ads on Platsbanken, which under-represents tech jobs (many employers post only on LinkedIn, Teamtailor
or their own site). Read shares and trends, not market size. Details in the methodology resource.

## Data

Job ads: [JobTech / Arbetsförmedlingen](https://jobtechdev.se) (CC0). Employer industry: SCB's company register.
The served file holds codes, employer names, labels and skill hits only: no ad text and no contact details.

## Licence

Code: [MIT](https://github.com/epereira99/swedish-job-market-mcp/blob/main/LICENSE). The job ads keep their own licence (CC0).
