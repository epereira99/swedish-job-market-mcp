# Project Brief: Swedish Job Market MCP

> **How to use this file:** put it in the root of a new repo as `CLAUDE.md`, with `docs/DECISIONS.md` next to it, and tell
> Claude Code: *"Read CLAUDE.md and docs/DECISIONS.md, then let's start with Checkpoint 0."* Work one checkpoint at a time.

---

## 1. Context

I'm Eduardo, and this is a portfolio project. Its sibling, `epereira99/portfolio-rag`, already covers RAG, LLM evaluation
(Promptfoo, calibrated judge), tracing (Langfuse), FastAPI and Docker. **This project covers what that one doesn't:**
MCP / agent tooling, data engineering at scale, cloud deployment with Terraform, CI/CD, and a real data-science analysis.

**What it is:** an MCP server that lets AI assistants (Claude, ChatGPT, Copilot, Cursor) answer questions about the
Swedish tech job market from real data, e.g. *"How has demand for Kubernetes in Stockholm data-engineering ads changed
since 2016?"* The data is Arbetsförmedlingen's open job ads (JobTech Historical Ads + JobSearch, CC0 licence).

**Why it's different:** existing tools (Apify actors, scrapers) only *search* job ads. This one *analyses* them: skill
trends over time, sliced by region, role, employer/industry and seniority, with a skill extraction that catches newer
tools the official tags miss. See `docs/DECISIONS.md` for the competitor research.

**Users (equal weight):** people evaluating the project (needs to be demoable and well written up), me (needs to be
genuinely useful), and other job seekers/developers (needs easy install and good docs).

## 2. Guiding principle (same as portfolio-rag)

**Every piece of complexity must earn its place by moving an eval number or fixing an observed failure.**

- Start simple, measure, then improve. Rejected ideas get documented with the reason.
- No frameworks or dependencies "because they're popular". Ask me first and justify it.
- Every number shown to a user must be traceable to a SQL query over the shipped data.

## 3. Scope

### In scope (v1)
- Data: **Data/IT occupation field, 2016 → today** (JobTech Historical Ads + JobSearch for recent ads), plus Data/IT
  jobs the taxonomy files under other fields: five Data/IT occupations (e.g. Dataingenjör) and ads whose title names
  a Data/IT role (DECISIONS C29)
- Pipeline: download → filter → deduplicate → layered skill extraction → seniority → employer/industry → DuckDB file
- **One main MCP tool: `skill_trends`**, plus two small helpers (`resolve_terms`, `list_dimensions`) and one resource
  (methodology/data dictionary)
- Evaluations: skill extraction, seniority, tool correctness, agent tool use
- Deployment: Google Cloud Run, Terraform, GitHub Actions CI + weekly data refresh
- Distribution: PyPI package (runs locally over stdio via `uvx`) + hosted Streamable HTTP endpoint + MCP Registry listing
- Write-up: README with findings, methodology and limitations

### Explicit non-goals for v1 (do NOT build unless I ask)
- More analysis tools: role comparison, profile gap analysis, live ad search → **v2 backlog**
- Other occupation fields → only after v1 ships ("if it goes well we expand")
- BigQuery → **planned milestone after v1** (see section 7). Keep the query layer swappable, but don't build for it yet.
- Agent frameworks (LangChain, LangGraph, etc.), a web dashboard/frontend, user accounts or auth
- Shipping full ad text or any personal data (contact person names, emails, phone numbers) in the served data

## 4. Tech stack

| Layer | Choice | Notes |
|---|---|---|
| Language | Python 3.12, `uv` | Same conventions as portfolio-rag |
| MCP | Official MCP Python SDK (FastMCP API) | stdio for local, Streamable HTTP for hosted |
| Data processing | DuckDB + Parquet (Polars only if DuckDB SQL gets awkward) | Pipeline steps are re-runnable scripts |
| Served data | Single DuckDB file in Google Cloud Storage | Loaded by the container at startup |
| Skill extraction | JobTech tags → `skills.yaml` dictionary → cheap LLM pass | LLM via OpenRouter (same as portfolio-rag); model chosen by eval |
| Eval | pytest (deterministic) + Promptfoo or a small harness (agent tool use) | Results logged in `evals/results.md` |
| Cloud | Google Cloud Run, Artifact Registry, Cloud Storage | Scale to zero; budget alert |
| IaC | Terraform | All GCP resources, including budget alert and service accounts |
| CI/CD | GitHub Actions | Workload Identity Federation, no JSON keys |
| Lint/format | ruff | |

## 5. Design

> **Status:** all four sections were **reviewed and approved by me on 2026-11-13**. Items marked "decided" were
> explicit choices; don't reopen them without asking. Checkpoint 0 may still change details if the data proves an
> assumption wrong (e.g. the industry lookup): report it and propose the change, don't silently adapt.

### 5.1 Data pipeline (APPROVED 2026-11-13)

**Sources:** JobTech Historical Ads (bulk archive, filtered to the Data/IT occupation field, 2016 →) and JobTech
JobSearch for ads newer than the latest archive snapshot.

**Steps** (each a re-runnable script writing Parquet to `data/`):
1. **Download & filter**: Data/IT ads only; keep only the needed fields. Drop contact-person fields at this step.
2. **Deduplicate**: reposted ads (same employer + headline + month) count once.
3. **Skill extraction, layered**; every hit records which layer found it:
   - Layer 1: JobTech's own skill/enrichment tags, mapped to canonical skills.
   - Layer 2: curated dictionary `skills.yaml` (canonical name, Swedish + English aliases, category, e.g.
     `maskininlärning → machine learning`, `LangGraph → agent framework`). Version-controlled; word-boundary matching.
   - ~~Layer 3~~ **dropped from v1 (DECISIONS C26):** no LLM pass over the corpus; recall grows via the dictionary.
     Original plan: cheap LLM pass, only for ads where layers 1–2 find fewer than N skills. The LLM may only return
     dictionary skills, plus a separate `unknown_terms` list that I review to grow the dictionary.
4. **Seniority** (decided): rules first on title + text (`junior`, `senior`, `lead`, `nyexaminerad`,
   "3+ års erfarenhet", …) → `student | junior | mid | senior | unknown` (student added, DECISIONS C9); for ads the rules leave as `unknown`, the layer-3 LLM
   pass also labels seniority (same call, little extra cost). Store which method labelled each ad.
5. **Employer & industry**: employer name + org number come with the ad. Industry (SNI code) is **not** in the ads.
   Decided: look it up from SCB's company register by org number. **Verify feasibility and licence in Checkpoint 0**;
   if it doesn't work, industry is dropped from v1 (moves to the v2 backlog) and the employer filter stays.

**Served output:** one DuckDB file with
- `ads(ad_id, month, region_code, municipality_code, occupation_id, employer_name, employer_org_nr, industry_sni, seniority, language, working_hours)` (working_hours: DECISIONS C10)
- `ad_skills(ad_id, skill_id, layer, confidence)`
- `skills(skill_id, name, category, aliases)`, plus lookup tables for regions and occupations
- `meta(data_as_of, pipeline_version, dictionary_version, row_counts)`

The full ad text stays in the build-time Parquet only. Target size well under 1 GB (confirm in Checkpoint 0).

**Refresh:** weekly GitHub Action fetches new ads → rebuilds → validates (schema, row counts, sanity checks) →
uploads a versioned file to Cloud Storage → updates a `latest` pointer.

### 5.2 MCP interface (APPROVED 2026-11-13)

**`skill_trends`** (main tool)
- Inputs: `skills` (1–5 terms, any language/alias), `from` / `to` (month), `granularity` (`month | quarter | year`,
  default `quarter`), optional filters `region`, `occupation`, `employer`, `industry`, `seniority`.
- Output per skill and period: `ads_with_skill`, `total_ads` (matching the filters), `share` (= ads_with_skill /
  total_ads). **Share is the headline metric**, because total ad volume swings (e.g. COVID, hiring freezes).
- Also returns: resolved filters (what each term was mapped to), `data_as_of`, layer breakdown, and **warnings** for
  small samples (decided: warn when `total_ads < 30` in a period; the number is still returned) or unresolved terms.

**`resolve_terms(terms, kind)`**: maps free text to canonical skills/regions/occupations, with candidates when it's
ambiguous. **`list_dimensions(kind, query?)`**: browse the available skills, regions, occupations, industries.

**Resource `jobmarket://methodology`**: data dictionary, extraction method, known biases and limitations.

**Prompt `market_brief(role, region)`** (decided): a ready-made MCP prompt that guides the assistant to call
`skill_trends` for the role's key skills and write a short brief. One-click demo.

**Hosted access** (decided): open endpoint, no API key, per-IP rate limit; cost capped by the GCP budget alert.

**Behaviour:** read-only; deterministic SQL (no LLM calls at query time); errors written for an LLM to act on
("unknown skill 'kuberentes', did you mean 'kubernetes'?").

### 5.3 Evaluation (APPROVED 2026-11-13)

**Targets** (decided): measure the baseline first (JobTech tags alone), then agree targets with me **before** any
improvement is measured, as in portfolio-rag. Every run gets a row in `evals/results.md`.

**Labelling** (decided, revised 2026-11-17, see DECISIONS C5): an automatic LLM labeler labels ~1,000 ads; every skill
label quotes the ad text and labels whose quote isn't in the ad are dropped. I label 50 ads **blind** (10 to tune the
labeler, 40 held out); the labeler's precision/recall against my 40 is reported next to every eval number. Cheap models
first; a stronger model only if the labeler misses its agreed target. I approve the method, the target and my 50 labels.

1. **Skill extraction:** ~1,000 labelled ads, stratified by year (2016–2026) and language (sv/en). Precision/recall
   overall, per layer and per year. Key comparison: JobTech tags alone vs. layered.
2. **Seniority:** the same ~1,000 ads; accuracy, confusion matrix, share of `unknown`, rules-only vs. rules + LLM.
3. **Tool correctness (deterministic):** `skill_trends` results on a small fixture database match hand-written SQL
   exactly; edge cases (empty periods, unknown terms, small samples).
4. **Agent tool use** (decided: **3–4 models including open-weight**, e.g. Claude Haiku, a GPT-mini-class model, and
   1–2 open-weight models such as Llama/Qwen/Mistral via OpenRouter; final list chosen at Checkpoint 5 by cost and
   tool-calling support): ~40 natural-language questions. Check tool choice, argument accuracy, and that the
   final answer's numbers match the tool output. Result: a per-model table in the README. Use Promptfoo if its MCP
   support fits, otherwise a small harness.

**CI** (decided): deterministic tests (3 + dictionary/seniority rule tests) run on every push. LLM-based evals
(1, 2, 4) run manually when a relevant change is made; never automatically.

### 5.4 Deployment & operations (APPROVED 2026-11-13)

- **Region** (decided, revised 2026-11-30, DECISIONS C34): `europe-north2` (Stockholm) for all resources.
- **Terraform:** Artifact Registry, Cloud Run service (min 0 / max 2 instances), Cloud Storage bucket (versioned,
  data files publicly readable), service account with read-only bucket access, Workload Identity Federation for
  GitHub Actions, **budget alert at $10/month** (decided) with notifications at 50/90/100%.
- **Cloud Run:** each revision is **pinned to a specific data version** (env var), downloaded at startup;
  Streamable HTTP endpoint; open access with per-IP rate limit; structured logs (no IPs stored).
- **Data rollout** (decided): the weekly refresh workflow builds → validates → uploads a versioned file → **redeploys
  Cloud Run as a new revision pinned to that version**. Rollback = route traffic to the previous revision. If
  validation fails, nothing is uploaded or deployed and the workflow fails loudly.
- **GitHub Actions:** `ci.yml` on push (ruff + pytest + deterministic evals); `release.yml` on version tag
  (build/push image, deploy, publish to PyPI); `refresh.yml` weekly (above).
- **Local users** (decided): `uvx <package-name>` runs over stdio and **downloads the data file on first run from the
  public bucket**, caching it locally with a checksum; checks for a newer version at most once a day (with an
  option to disable). Hosted URL for remote clients; MCP Registry listing.

## 6. Repo structure (suggested)

```
swedish-job-market-mcp/
├── CLAUDE.md                 # this brief
├── docs/DECISIONS.md         # brainstorm decisions + research
├── skills.yaml               # the curated skill dictionary
├── src/se_jobmarket_mcp/
│   ├── config.py
│   ├── pipeline/             # download.py, filter.py, dedup.py, extract_skills.py, seniority.py, industry.py, build_db.py
│   ├── query.py              # all SQL lives here (the layer that gets swapped for BigQuery later)
│   ├── server.py             # MCP tools, helpers, resource
│   └── llm.py                # thin OpenRouter wrapper, used by the pipeline only
├── evals/                    # labelled sets, harnesses, results.md
├── tests/                    # unit tests + fixture DuckDB
├── infra/                    # Terraform
├── .github/workflows/        # ci.yml, release.yml, refresh.yml
├── notebooks/                # exploration + findings for the write-up
├── Dockerfile
└── README.md
```

## 7. Checkpoints

Work through these **in order**. At the end of each: stop, summarize, show the exit-criteria evidence, and wait for my
go-ahead.

### Checkpoint 0: Data spike (verify design assumptions)
- Download a sample of Historical Ads; confirm format, fields and how to filter on the Data/IT occupation field.
- Count Data/IT ads per year (2016 →) and estimate the final DuckDB file size.
- Measure JobTech skill-tag coverage on ~50 ads: does it catch newer tools (LangGraph, dbt, Terraform, MCP)?
- Check the employer → SNI industry lookup (feasibility, licence, match rate on a sample).
- Check how to fetch ads newer than the archive (JobSearch / JobStream).
- Flag any finding that contradicts the approved design (section 5) and propose the change to me.
- **Exit:** a short `docs/data-report.md` with counts, sizes, tag coverage and an industry go/no-go.

### Checkpoint 1: Ingestion pipeline
- Download, filter, dedup → `ads` table in Parquet. Re-runnable and idempotent. Unit tests for dedup and filtering.
- **Exit:** ad counts per year/region printed; dedup rate reported; no personal-data fields remain.

### Checkpoint 2: Skill dictionary + extraction layers 1–2 + baseline eval
- First version of `skills.yaml` (I review it). Layers 1 and 2.
- Build the labelled extraction set with me; agree targets; record the baseline (tags alone vs. tags + dictionary).
- **Exit:** baseline in `evals/results.md`.

### Checkpoint 3: LLM layer + seniority + industry
- Layer 3 (LLM) with an `unknown_terms` review loop; pick the model by eval and cost. Seniority rules + their eval.
  Industry join (if Checkpoint 0 was a go).
- **Exit:** extraction and seniority targets met, or the misses explained; cost of a full pipeline run measured.

### Checkpoint 4: DuckDB build + MCP server
- `build_db.py` → served file with `meta`. `query.py` + `server.py` (tool, helpers, resource). Fixture-DB tests.
- **Exit:** works end to end in Claude Desktop / Claude Code over stdio; deterministic tests pass.

### Checkpoint 5: Agent tool-use eval
- ~40 questions (I approve the set); measure tool choice, argument accuracy, answer-number fidelity. Improve
  tool descriptions and error messages based on the failures.
- **Exit:** targets met; results logged.

### Checkpoint 6: Cloud + CI/CD + distribution
- Terraform for all GCP resources; Cloud Run deploy; GitHub Actions (CI, release, weekly refresh); PyPI; MCP Registry.
- Remind me to set the budget alert amount and the LLM provider spend cap.
- **Exit:** public endpoint live; one weekly refresh has run successfully; `uvx` install works on a clean machine.

### Checkpoint 7: Findings + write-up
- Notebook with 3–5 real findings (e.g. the rise of LLM/agent skills since 2023, cloud provider shares in Stockholm).
- README: what it is, architecture diagram, methodology, eval results, decisions made and rejected, limitations, cost.
- **Exit:** someone can understand the project in 2 minutes.

### Milestone after v1: BigQuery + wider coverage
- Move the served data to BigQuery behind the same `query.py` interface; then expand beyond Data/IT. Measure latency
  and cost before vs. after.

## 8. Risk register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Platsbanken under-represents tech jobs (many firms post only on LinkedIn/Teamtailor) | High | Medium | State it plainly in README and the methodology resource; present trends and shares, not market size |
| JobTech tags miss modern tools, so trends for new skills are wrong | High | High | Layered extraction; measure per layer; dictionary review loop |
| Vocabulary drift 2016 → 2026 (renamed tools, new terms) | Medium | Medium | Aliases in `skills.yaml`; per-year recall in the extraction eval |
| Swedish/English mixed ad text | High | Medium | Bilingual aliases; stratify the labelled set by language |
| Seniority inference is unreliable | Medium | Medium | Rules + own eval; allow `unknown`; flag low confidence in output |
| Industry (SNI) lookup not feasible or not licensed for reuse | Medium | Low | Go/no-go in Checkpoint 0; drop industry from v1 if needed |
| Personal data in ads (contact names, phones, emails) | Medium | High | Drop those fields at ingestion; test that they never reach the served file |
| Small samples give misleading shares (narrow filters) | High | Medium | Return `total_ads`; warnings below a threshold |
| JobTech API/archive format changes or downtime (Taxonomy API is only guaranteed in office hours) | Low | Medium | Cache raw downloads; keep a local Taxonomy copy; refresh workflow fails loudly, the served file stays on the last good version |
| LLM extraction cost or non-repeatability | Medium | Low | LLM only on the residual ads; cache results by ad id + dictionary version; pinned model |
| Served file grows too big for fast cold starts | Low | Medium | No ad text served; measure in Checkpoint 0; BigQuery milestone |
| Scope creep (more tools, dashboard, more occupations) | High | Medium | Non-goals list; v2 backlog in `docs/DECISIONS.md` |
| GCP costs | Low | Low | Scale to zero; Terraform-managed budget alert |

## 9. Working rules for Claude Code

1. One checkpoint at a time. Stop at the end of each and report against the exit criteria.
2. Never invent labels, eval answers or findings. I approve every golden question, my blind labels, and the automatic
   labeler's method and target (DECISIONS C5); its measured error rate is reported with every eval number.
3. Ask before adding any dependency not in section 4, and explain why it's needed.
4. Secrets in `.env` (never committed); maintain `.env.example`. No service-account JSON keys anywhere.
5. Unit tests for every deterministic part (filtering, dedup, dictionary matching, seniority rules, SQL).
6. Every eval run gets a row in `evals/results.md` (date, git hash, change, metrics).
7. All SQL lives in `query.py` / pipeline modules, never inline in the MCP tool functions.
8. Prefer small, readable modules; this repo is also a portfolio piece people will read.
9. When unsure between two approaches, present both briefly with trade-offs and let me choose.

## 10. Open questions to ask me early

- Repo and PyPI package name?
- Which LLM for layer 3 (reuse OpenRouter credits?) and the monthly spend cap?
- GCP account, project id and free credits? (Budget alert is decided: $10/month.)
- ~~Labelling time~~ Decided 2026-11-17: automatic labeler + 50 blind ads by me (~3 h, one sitting).
- Which 3–4 models for the agent tool-use eval (decide at Checkpoint 5)?
- Langfuse tracing on the hosted server: wanted, or structured logs only?
