# Decisions & Research Log: Swedish Job Market MCP

Companion to `CLAUDE.md`. It records what was decided in the planning brainstorm (13 Nov 2026), why, and the research
behind it, so the build agent doesn't reopen settled questions.

## 1. Why this project

- Already covered by `portfolio-rag` (live, evaluated): RAG, hybrid search, Promptfoo, calibrated LLM judge, Langfuse,
  FastAPI, Docker, Fly.io.
- **Still uncovered, and targeted by this project:** MCP, a major cloud provider + Terraform, CI/CD, data engineering on
  millions of rows, a published data-science analysis.

### Options considered and rejected
| Option | Why not |
|---|---|
| Upgrade portfolio-rag further | Already done to a high standard; only CI is missing (small separate task) |
| MCP wrapper for SCB / Trafiklab / Platsbanken | Already exist (see section 3) |
| Same idea for Portuguese platforms | Already covered (see section 3); the remaining gaps (IEFP jobs, Porto transport) have no official API |

## 2. Brainstorm decisions (13 Nov 2026)

| # | Question | Decision | Notes |
|---|---|---|---|
| 1 | Main user for v1 | **Equal mix:** people evaluating the project, me, other job seekers | So scope elsewhere is kept tight |
| 2 | Data scope | **Data/IT occupation field only** | "If it goes well we expand" |
| 3 | Time range | **2016 → today** | Longer trend story; more vocabulary drift to handle |
| 4 | Skill extraction | **Layered: JobTech tags + dictionary + LLM on the residual** | Low cost, each layer evaluable |
| 5 | Cloud | **Google Cloud Run** | Terraform either way |
| 6 | v1 tools | **Skill trends over time only** | Plus helpers `resolve_terms` and `list_dimensions` (needed anyway) |
| 7 | Filters | **Region/city, occupation/role, employer/industry, seniority** (all four) | Seniority is inferred, so it gets its own eval |
| 8 | Data architecture | **DuckDB file now, BigQuery as a planned milestone** | Query layer kept swappable |

### Design review decisions (13 Nov 2026, all four sections of `CLAUDE.md` §5 approved)

| # | Section | Question | Decision |
|---|---|---|---|
| 9 | 5.1 Pipeline | Industry filter (not in the ads) | **Try SCB company-register lookup (SNI by org number); drop to v2 if it fails.** Employer filter stays either way |
| 10 | 5.1 Pipeline | Seniority inference | **Rules first, LLM labels the rules' `unknown`s** (same layer-3 call) |
| 11 | 5.1 Pipeline | Rest of the pipeline | **Approved as written** |
| 12 | 5.2 Interface | Headline metric | **Share of matching ads, counts included** (robust to total-volume swings) |
| 13 | 5.2 Interface | Small samples | **Warn below 30 ads per period**; number still returned |
| 14 | 5.2 Interface | Hosted access | **Open, per-IP rate limit**, no API key |
| 15 | 5.2 Interface | MCP prompt | **Yes: one `market_brief(role, region)` prompt** |
| 16 | 5.3 Eval | Labelling | **LLM pre-labels, I correct; 30 ads labelled blind first** to measure anchoring |
| 17 | 5.3 Eval | When to set targets | **After the baseline**, before improvements are measured |
| 18 | 5.3 Eval | Agent-eval models | **3–4 models incl. open-weight** (final list at Checkpoint 5) |
| 19 | 5.3 Eval | CI | **Deterministic tests on push; LLM evals manual only** |
| 20 | 5.4 Deploy | Local data delivery | **Download on first run from a public bucket**, cached with checksum |
| 21 | 5.4 Deploy | Data rollout | **Refresh workflow redeploys Cloud Run, revision pinned to a data version** |
| 22 | 5.4 Deploy | Region | ~~europe-north1 (Finland)~~ **europe-north2 (Stockholm)**, see C34 |
| 23 | 5.4 Deploy | Budget alert | **$10/month**, alerts at 50/90/100% |

### v2 backlog (do not build in v1)
- `compare_roles` (e.g. Data Scientist vs AI Engineer)
- `profile_gap` (my skills vs a role's demand), useful to me and other job seekers
- `search_ads` (live search; exists elsewhere, so low priority)
- Other occupation fields; BigQuery (planned milestone)

## 3. Research findings (13 Nov 2026)

### What already exists (why a plain wrapper wouldn't stand out)
**Sweden**
- SCB (Statistics Sweden): several MCP servers, including a hosted one covering 1,200+ tables
  (`isakskogstad/SCB-MCP`, `hjalmarw/scb-mcp`, `scb-opendata-mcp` on PyPI).
- Transport: Trafikverket MCP servers and an SL/Trafiklab journey-planner MCP.
- Platsbanken / JobTech JobSearch: multiple Apify actors expose job **search** to MCP clients.
  None found that does **trend analysis** of skills over time. This is the gap the project targets.

**Portugal (checked as an alternative)**
- `portugal-mcp` (PyPI): 47 tools covering IPMA, INE, Banco de Portugal, Parliament, Portal BASE, dados.gov.pt, SNS,
  Infarmed, DGEG, MOBI.E, Carris Metropolitana, CP, Metro de Lisboa, Carris, Fertagus, wildfires.
- `mcp-pt` (npm); Pipeworx hosted INE and dados.gov.pt servers; IPMA server; Portuguese law MCP.
- Gaps: STCP / Metro do Porto (no current official feed); IEFP job ads (only a paid Apify scraper, no public API found).

### Data source facts (verify in Checkpoint 0)
- JobTech Historical Ads: about **6.9 million** Platsbanken ads since 2006, enriched with skills and remote-work data.
  https://jobtechdev.se/en/components/historical-ads
- JobSearch API: free, **no API key**, ads published under **CC0**. https://jobtechdev.se/en/components/jobsearch
- JobTech Taxonomy API: occupation/skill concepts, ESCO-compatible. Uptime is only committed during office hours;
  they recommend a local copy as a fallback. https://taxonomy.api.jobtechdev.se
- SCB PxWebApi v2 launched Oct 2025; v1 works until the 2026/2027 year-end (only relevant if SCB data is added).

## 4. Conventions inherited from portfolio-rag

- Python 3.12, `uv`, `src/` layout, pydantic-settings for config, pytest.
- Guiding principle: complexity must earn its place by moving an eval number; rejected ideas get documented.
- `evals/results.md` logs every run; targets are agreed before measuring; I approve all golden/labelled data.
- README style: headline numbers table, architecture diagram (Mermaid), "decisions kept and rejected" table,
  known limitations, how to run it.
- LLM access via OpenRouter, called with `httpx` through a thin provider-agnostic wrapper.

## 6. Checkpoint 0 decisions (13 Nov 2026)

Evidence in `docs/data-report.md` §6. All six proposals approved:

| # | Decision |
|---|---|
| P1 | Industry filter covers **2021+ only** (no org nr in 2016–2020 ads); warning when used with earlier dates. Employer filter matches by name; name-based SNI backfill → v2 backlog |
| P2 | SNI from the **SCB bulk file** (high-value dataset), not the SCB API; file date stored in `meta` |
| P3 | Staffing firms (SNI 78, ~28% of ads) documented in the methodology resource; SNI exposed at 2-digit level |
| P4 | Ads after the archive: Historical API ∪ JobSearch, merged on `original_id`; layer-1 tags via the JobAd Enrichments API |
| P5 | `original_id` is the source key across archive and APIs. *Refined at Checkpoint 1:* JobSearch ads have no `original_id` (and no shared `id`), so they fall back to their own `id`; a JobSearch/Historical API pair of the same ad is merged by the repost rule (employer + headline + month) |
| P6 | ~~Use `municipality_patched` archive files for 2018–2019~~ *Corrected at Checkpoint 1:* the full enriched files (`berikade/kompletta`) for 2018–2019 are already patched (99.8% occupation fields filled; only the 1% samples are unpatched), so every period uses the enriched files |
| P7 | Layer-1 tags: **re-tag all ads (2016 → today) once via the JobAd Enrichments API** (threshold 0.5), so every year uses the same tagger version and trends have no artificial break at the archive/API boundary. The archive's own tags are not used |
| P8 | SCB bulk-file licence: no licence text found on Bolagsverket/SCB pages (checked by Eduardo). **Assumed OK** under EU HVD rules (Reg. 2023/138: CC BY 4.0 or more permissive). We ship only `org_nr → SNI code`, with attribution to SCB in the methodology resource. If a restrictive licence turns up, drop industry to v2 |
| N1 | Names: repo `swedish-job-market-mcp`, Python module `se_jobmarket_mcp`, PyPI package `se-jobmarket-mcp` (free on PyPI on 2026-11-13) |

## 7. Checkpoint 1 decisions (17 Nov 2026)

| # | Decision |
|---|---|
| C1 | **Unit of counting = one ad, not one copy.** Repost dedup (employer + headline + month) is kept: removed copies are re-publications (24.7k groups in the same municipality) and mass postings (e.g. one employer posting the same remote ad in 264 municipalities every month in 2022–23). Counting copies would let a single employer move national skill shares. Hiring volume is *not* measured by ad counts; the methodology resource says so |
| C2 | **Multi-location postings** (option B): the kept ad stores `region_codes`, every county its group was posted in. National counts stay at one per ad; a region filter counts the ad in each county it was posted in |
| C3 | **Vacancies**: `number_of_vacancies` is kept as `vacancies`, taking the group's maximum rather than the sum (copies each say "1"). Whether `skill_trends` also returns a vacancy-weighted share is decided at Checkpoint 4 (it changes the approved output, and a few "50 vacancies" ads would swing it) |
| C4 | **Region fix**: 2016–2017 ads have no `region_code`, only a municipality; the county is derived from the municipality code's first two digits (never mismatched where both exist). Code `90` ("Ospecificerad arbetsort") is stored as no region |
| C5 | **Automatic labelling** (replaces "LLM pre-labels, I correct", §5.3). An LLM labeler labels ~1,000 ads stratified by year and language (skills + seniority). Skill labels are open-vocabulary, not limited to `skills.yaml`, and must quote the ad; labels whose quote isn't in the text are dropped by code. Eduardo labels 50 ads blind: 10 to tune the labeler's prompt, 40 held out, never used for tuning. **Cheap models first** (prompting, quotes, optionally a vote of 2–3 models from different families); a stronger model only if the labeler misses its target on the 40. The target is agreed before the first measurement. Circularity check: the extraction layers are also scored directly on the 40 human ads; if layer 3 (LLM) looks much better on the machine labels than on the human ones, the labeler is sharing its errors. Reason: ~5× more ads (per-year recall becomes measurable) for ~3 h of human time instead of ~10–12 h |
| C6 | **Labeler targets** (agreed 2026-11-17, before any measurement): on the 40 held-out human ads, skill labels precision ≥ 90% and recall ≥ 85%; seniority accuracy ≥ 85%. Below target → next step in the escalation (one cheap model → vote of 2–3 cheap models → one stronger model) |
| C7 | **Spoken-language requirements are labelled** (Eduardo, 2026-11-17): `languages_required` and `languages_merit` per ad, kept apart from skills. Reason: "do I need Swedish?" is a key question for job seekers in Stockholm. JobTech's structured `must_have`/`nice_to_have.languages` fields are filled in only 5.3% of 2025 ads, so requirements must come from the ad text. How they are extracted (rules + the layer-3 LLM call) and exposed (a `skill_trends` filter or output) is decided at Checkpoints 3–4; labelling them now costs little extra |
| C7a | Language labels distinguish **not stated** from **none required**: both fields are `unknown` when the ad says nothing about languages; otherwise both are lists (`[]` allowed). Shares of "requires Swedish" are computed over ads that state languages, with the unknown share reported next to them |
| C8 | `skills.yaml` **v1 approved** by Eduardo (2026-11-17): 237 skills, 18 categories, exact-case names for ambiguous words, merged tools as drafted, "MCP" alone not matched |
| C9 | **Seniority gets a fifth value, `student`** (Eduardo, 2026-11-18): student jobs, thesis projects (exjobb), internships and summer jobs. Reason: they aren't hires after graduation, and headline matches put them at ~1–1.5% of ads vs. ~2.5–6% with "junior", so folding them in would make up roughly 20–35% of the junior bucket. Trainee and graduate programmes stay `junior`. Tie-break: label the **lowest level the ad accepts** (an ad open to both experienced people and recent graduates is `junior`) |
| C10 | **`working_hours` kept at ingestion** (Eduardo, 2026-11-18): JobTech's structured `working_hours_type`, ~99% filled, normalized to `full_time \| part_time \| both`. Part-time is ~1–3% of Data/IT ads. Whether `skill_trends` gets a `working_hours` filter is decided at Checkpoint 4, once small-sample counts are known |
| C11 | **PyYAML added** (Eduardo, 2026-11-18) to read `skills.yaml` and the label files |
| C12 | **Blind labels reviewed once, with suggestions from Claude** (2026-11-18). After Eduardo labelled all 50 ads, Claude read them against the guide and suggested fixes; Eduardo accepted all of them: 17 language fields `unknown` → `[]` (format), 4 language corrections, 12 seniority changes, typo/duplicate fixes, removal of entries the guide excludes, 128 skills Eduardo had missed added and 19 entries removed (plus 1 duplicate): 251 → 359 skill labels. Guide answers (all approved): **A** certifications, standards and regulations are labelled; **B** project management is labelled when the job asks for it; **C** no manager rule: "Lead" in the title is `senior`, "chef"/"manager" alone is no signal; **D** rules are applied literally ("minst 2 år" → `junior`). Caveat, reported with the labeler's agreement score: the 40 test labels are no longer strictly blind to an LLM, so the labeler is tuned on the 10 dev ads only and its agreement on the 40 may be slightly optimistic |
| C13 | **`skills.yaml` v2 approved** (Eduardo, 2026-11-18): 359 skills (v1: 237). Built from the labeler's canonical names on a separate **discovery sample** of 506 ads (no eval or human-labelled ads), taking skills found in 2+ ads; Swedish, English and spelling variants are aliases of one skill. Left out: generic words, business skills, role and degree words, entries that in the discovery ads mostly matched context (electronics, frontend, backend, QA, algorithms: 11–27% of hits confirmed), and words that mostly mean something else (bare Teams/Word, Chef, Vattenfall, säkerhetsskydd, singular database/databas, "user experience"). Effect on the 40 human test ads, layer 2: P 83.7% → 79.7%, R_all 59.5% → 67.8%. Finding: some v1 skills are often matched in text about the company, not the job (UX, telecom, cloud); a word list can't separate these, which is layer 3's job |
| C14 | **Consistency through canonical skills, plus adjudication** (Eduardo, 2026-11-18). The labeler returns, for each skill, the ad's wording (for the quote check) and a canonical English name, the same for every language and spelling; labels are deduplicated by canonical name and compared on dictionary skills, so spelling and language never count as disagreement. Human labels stay as written (the label rewrite proposed earlier was dropped). Because the models label in more detail than the human, Eduardo adjudicates the model-only skills on the 40 test ads (valid / not a skill); agreement is reported against the human labels alone and against human + accepted, side by side. Caveat: reviewing model suggestions can bias toward accepting them |
| C15 | **Skills stay flat, grouped by `category` only; no skill hierarchy** (Eduardo, 2026-11-19). Each skill has one `category` (Python → language, Firewalls → network). A `parent` tree was rejected: a language or tool belongs to many roles (Python in data science, backend, embedded), so parents would be many-to-many, and roles are already the `occupation` filter. Broad skills that ads ask for by name (Networking, Cloud, Machine learning) stay skills in their own right. A hierarchy would also complicate scoring ("Networking" predicted where "Firewalls" is labelled). Open for Checkpoint 4: whether `skill_trends` also accepts a category, to get totals by group |
| C16 | **Tighter labelling rules and a pooled reference** (Eduardo, 2026-11-19). The human labels are not treated as the truth: Eduardo isn't a domain expert and may have missed or over-labelled skills. (1) `evals/labeling_guide.md` gets explicit, ordered "don't label" rules (not about the job, roles and titles, education, generic activities and words, work products, soft and business skills, languages and clearance) plus "label what the ad names, no more", written from the adjudication decisions; the prompt's own precision rules move into the guide, so there is one rule text. (2) The reference on the 40 test ads is a **pool**: every label from Eduardo or DeepSeek, each judged valid under the rules; Eduardo's own labels are checked too (Claude flags rule breaks, Eduardo confirms). Precision = DeepSeek labels judged valid; recall = valid pool labels DeepSeek found. (3) C6 targets unchanged (P ≥ 90%, R ≥ 85%, seniority ≥ 85%). (4) DeepSeek V4.1 Flash stays the labeler; the vote and the stronger-model steps are not used. Caveats: the rules were written from these 40 ads, so results are somewhat optimistic; recall can't count skills that nobody found |
| C17 | **DeepSeek is the labeler, judged on dictionary skills; the dictionary grows from discovery ads** (Eduardo, 2026-11-19). On the judged pool DeepSeek V4.1 Flash scores P 80.2% / R 91.4% overall, but P 94.8% / R 91.1% on labels that map to a dictionary skill, and seniority 95%. The extraction eval's P and R only use dictionary-mapped labels, so C6 is judged on those; R_all is reported as measured and corrected for the measured precision of out-of-dictionary labels (52%). Next: rerun the 506 discovery ads with the new prompt, review the out-of-dictionary candidates (Claude pre-filters rule breaks, Eduardo picks) into `skills.yaml` v3, and repeat until the remaining candidates each appear in fewer than 3 of the 506 ads; layer 2 is scored on the judged pool after each round. Only then are the 1,012 eval ads labelled. Open for Checkpoint 3: layer 3 must not be graded against its own labels, so it uses another model than the labeler, or is scored on the judged pool |
| C18 | **`skills.yaml` v3 and the job-title rule** (Eduardo, 2026-11-19). From the 506 discovery ads relabelled under the C16 guide: candidates in 3+ ads whose layer-2 matches DeepSeek confirmed in 67%+ of ads (Frontend development, Algorithms, SaaS, System design, Animation; aliases for IT-arkitektur, fiber, data pipelines, visual design) and Eduardo's borderline picks (Backend development, service management → ITSM, kravinsamling → requirements, Quality assurance); "systemförvaltning" removed from System administration (it means maintenance management). 359 → 366 skills. Backend's low confirmation (46%) came from the guide, not the matcher: rule 2 excluded job titles, so DeepSeek skipped "Senior Backend Engineer"; by hand ~88% of its matches are about the job. Rule 2 now reads: a title is not itself a skill, but the technology or domain it names is ("Backend-utvecklare inom Java" → backend, Java); colleagues' roles give nothing. Also: adjudication decisions now add up over rounds and remember the ad's wording, after round-1 decisions on skills DeepSeek no longer found were lost from the pool in round 2 |
| C19 | **`skills.yaml` v4; the dictionary is done for Checkpoint 2** (Eduardo, 2026-11-19). Second round on the 506 discovery ads after the job-title fix: Full-stack development (59% of matches confirmed), Mobile device management (MDM), 3D modeling, and aliases software design → Software architecture, GUI → UI design. 366 → 369 skills. Left out: mechatronics (27%), solution design (50%), rule breaks, and "shell" (the company). Stop rule (C17) reached: every remaining candidate in 3+ ads breaks a rule or was rejected; a further round would only find skills in ~3 of 506 ads (0.6%) |
| C20 | **Checkpoint 3 targets for layer 3** (agreed 2026-11-19, before any layer-3 measurement), on the 1,012 eval ads against DeepSeek's labels: R_all\* (out-of-dictionary labels weighted by the labeler's 50% precision on them) ≥ 80% overall (baseline 68.7%) and ≥ 75% in every year; P ≥ 80% (baseline 82.8%); and on the 40-ad judged pool P ≥ 85% (baseline 86.0%). Layer 3 does not use the labeler's model, or it is scored on the judged pool only (C17). Seniority targets are agreed at the start of Checkpoint 3 |
| C21 | **Seniority: targets and scope** (Eduardo, 2026-11-19, after the rules baseline, before any LLM measurement). Rules + LLM must reach (1) accuracy ≥ 90% on the 40 human test ads (rules alone: 90.0%) and (2) on the 1,012 eval ads an unknown share ≤ 43% (rules: 47.7%; DeepSeek: 41.0%) and accuracy ≥ 82% against DeepSeek (rules: 77.7%). (3) Because DeepSeek is a weak seniority reference (87.5% vs the human), Eduardo judges 50 random eval ads where the rules and DeepSeek disagree, blind to which proposal came from which. Scope (option B): the LLM labels seniority only inside the layer-3 call (ads with few skills); elsewhere `unknown` stays, and every seniority figure reports the unknown share. Running the LLM on all 205k rules-unknown ads was rejected as too expensive |
| C22 | **Seniority rules revised** (Eduardo, 2026-11-19, while judging the C21 disagreements; replaces the C9 tie-break and guide rule D). Ordered rules: (1) a student title → student; (2) junior / graduate / nyexaminerad / early career about the role → junior, always; (3) senior or lead in the title, or about the role in the text → senior; (4) years of experience give mid (up to 3) or senior (4+), never junior, and **the highest requirement counts** ("5+ years, and 2+ years of Kafka" is senior), a range by its minimum; (5) a student offer in the text alone → student; (6) otherwise unknown. "Junior" / "senior" in the text count only when they describe the role, not colleagues. Reason: a senior role doesn't need 5+ years in every skill, and "minst 2 år" describes an experienced hire. Consequence: the 23 judged ads written before this rule are no longer a clean test (the rules were adjusted on them); the 27 judged after it are; DeepSeek's eval and dev seniority labels and the 40 human test seniority labels were made under the old rules and must be relabelled |
| C23 | **Seniority judging by an independent model, plus two rule additions** (Eduardo, 2026-11-19). The 27 unjudged disagreements were labelled blind by Claude Sonnet 5.5 (guide's seniority section + the ad; reasoning on, because the model requires it), with 10 spot-checked by Eduardo; judge–Eduardo agreement 76% (25 of 33), reported with the result. Claude did not judge, because it wrote the rules. Added rules: an article before senior / junior describes the role ("en senior systemkonsult"); director / direktör in the title is senior. "Erfaren" / "experienced" in the text stays no signal (Eduardo's answer on ad 03) |
| C24 | **Under 2 years is junior** (Eduardo, 2026-11-19, reviewing the 9 flagged test labels; amends C22 row 4). Years of experience: under 2 → junior, unless it is management or leadership experience ("1 år av testledning", "2 years management") → mid; 2–3 → mid; 4+ → senior. "Något års" (about a year) and "något eller några års" (a range from one) → junior; "senior experience" → senior. Chosen as "under 2" (Eduardo's words), which fits 4 of his 5 answers on such ads; Test labels changed by Eduardo: 23 and 48 unknown → junior, 25 mid → senior ("minst 4 år"), 45 junior → mid ("minst 2 år"). All 9 flagged labels were reviewed; the 40 test ads now follow the C24 rules |
| C25 | **Seniority targets for rules + LLM** (Eduardo, 2026-11-19; replace C21's, which were set against the pre-C22 reference). (1) On the 1,012 eval ads against DeepSeek relabelled under the same guide: accuracy ≥ 88% (rules alone 84.9%) and unknown share ≤ 40% (rules 44.0%, DeepSeek 39.7%). (2) On the 40 human test ads (now consistent with the rules by review, so not an accuracy test): the LLM labels at most 1 of the 14 human-`unknown` ads and changes none of the ads the rules label. (3) The 50-ad judging set is reported without a target (used for tuning). If layer 3 uses DeepSeek, (1) grades DeepSeek against itself and only (2) counts |
| C26 | **No LLM pass over the corpus in v1; layer 3 dropped** (Eduardo, 2026-11-26; replaces the layer-3 parts of §5.1 steps 3–4, C20, C21's scope and C25). Spending $30–150 on LLM labelling of the corpus is out of the question. Measured first: Qwen 3.5 Flash broke the JSON schema on 67% of calls; and a *perfect* dictionary-only layer 3 reaches R_all\* 70.9% on thin ads (N=5) and 74.5% on every ad, below C20's 80%, because layer 2 already finds 92% of dictionary skills and the gap is skills outside the dictionary (results.md, Layer 3). So: skills = tags + dictionary, and recall grows by growing `skills.yaml` from ~2,000 more discovery ads (DeepSeek, ~$1.20; never eval ads), reviewed as in v2–v4 (this is the `unknown_terms` loop). Seniority = rules only, unknown share reported with every figure; the new discovery ads (labelled under the current guide) are the dev set for rule tuning. LLM use stays in evaluation and dictionary discovery only; full pipeline run cost $0. Targets, agreed before measuring: on the 1,012 eval ads R_all\* ≥ 72% with P ≥ 80%, judged pool P ≥ 85%; seniority rules accuracy ≥ 85% with unknown ≤ 44%. Industry (SNI) join built for 2021+ (Checkpoint 0 go) |

### C27. Dictionary v5 and the skill targets (2026-11-26)

- **Decision:** Eduardo reviewed the 96 v5 candidates from the second discovery round (C26) and accepted all of
  them, including the 29 borderline ones below the C18 67% bar. Claude wrote the entries for the items without a
  proposal; routers became an alias of routing and switching ("routrar" was already there), network operations and
  test planning aliases of networking and test management, advanced analytics an alias of data analysis, and
  Microsoft products was merged into Microsoft platform. `skills.yaml` v5: 453 skills.
- **Result** (`evals/results.md`, measured once): P 82.3% (target ≥ 80%, met), R_all\* 70.9% (≥ 72%, missed),
  judged-pool P 84.9% (≥ 85%, missed by one prediction in 265).
- **Why the misses stand:** the remaining out-of-dictionary labels are a long tail (55% are terms in one ad of 1,012)
  plus generic terms excluded on purpose; closing the gap would need either an LLM pass over the corpus (ruled out
  on cost, C26) or tuning on the eval ads. Recall keeps growing through the dictionary review loop after v1.

### C28. Checkpoint 4 implementation details (proposed by Claude, approved by Eduardo 2026-11-27)

- **MCP SDK 2.x:** `mcp` 2.3.0, where FastMCP is now `MCPServer`; same decorator API (tools, resource, prompt).
- **`ads.region_codes` (a list) instead of `region_code`:** dedup (Checkpoint 1) keeps every county a repost group
  was posted in (8,873 ads have more than one), so a county filter counts such an ad in each of its counties.
- **`from_month` / `to_month`** instead of `from` / `to` (a Python keyword); both take `YYYY-MM` or `YYYY`.
- **Occupation filter** takes an occupation (106, e.g. "Data scientist") or an occupation group (12, SSYK 4-digit).
  "Dataingenjör" (5,826 ads since 2016 in the Historical API) and "Dataanalytiker" (392) sit outside the Data/IT
  field (SSYK 3113 engineering, 2431 marketing), so the Data/IT filter (§3) leaves them out; the methodology
  resource says so. Open: whether to add these two occupations to the ingestion filter.
- **Employer filter** matches every employer name containing the term (≥ 3 characters, at most 50 names), and the
  result lists the names it used, because one company appears under many names ("Volvo Car Corporation", "Volvo
  Cars", ...). Org numbers are served too; none of them is a personnummer (all start with 2, 5, 7, 8 or 9).
- **Names from the JobTech Taxonomy** (occupations, groups, SNI 2007 divisions), saved once as a local copy
  (`pipeline/taxonomy.py`); county names as the ads write them.
- **Term resolution:** exact name, alias or id, ignoring case; for counties, occupations and industries also a term
  that starts a word in exactly one name ("Stockholm"); never on part of a skill name. Otherwise candidates.
- **Not built, still open:** a `working_hours` filter (C10) and a skill `category` input (C15).

### C29. Data/IT jobs outside the Data/IT field are included (Eduardo, 2026-11-27; changes §3 scope)

- **Finding:** the JobTech taxonomy files some Data/IT jobs under other occupation fields, so the Data/IT field
  filter missed them. "Dataingenjör" (5,826 ads since 2016 in the Historical API) sits under SSYK 3113
  (engineering); its ads are mostly data engineers, data scientists and software developers. In the raw 2019 and
  2025 archives, about 2,300 and 2,700 tech-looking titles sat outside the field, against ~43,000 and ~37,000 field ads.
- **Decision (option B of three):** an ad is in scope when (1) it is in the Data/IT field, or (2) its occupation
  is one of five Data/IT occupations filed elsewhere (Dataingenjör, Dataanalytiker, CIO/IT-chef, Driftchef data,
  GIS-ingenjör), or (3) its title names a Data/IT role (`filter.TECH_TITLE`: data engineer / scientist / analyst,
  software, developer roles with a tech prefix, DevOps, cloud roles, ML/AI roles, IT roles, cybersecurity and
  information security, databases, GIS, ...). Eduardo: tech management, sales, PhD and thesis ads may be part of
  the data. Excluded on purpose: "Business Developer", "systemingenjör" (systems engineering), a bare
  "programmering", a bare "cloud", a bare "AI" outside research titles, and teaching or machining jobs.
  `ads.included_by` records which rule took each ad. Rejected: (A) whole occupations only (misses the developers
  and data analysts spread over other fields); (C) field only, with a note.
- **Precision:** on a random sample of title matches from 2019 and 2025, Claude's reading is that about 9 in 10 are
  Data/IT jobs or the roles above; the misses found (trainer and course-leader titles) were then excluded.
  Not a labelled eval. The extraction and seniority evals were measured on Data/IT-field ads only.
- **Cost:** $0 (rule-based); full re-ingestion. The API tail now fetches every ad and applies the rule locally,
  because the APIs can't filter on titles.
- **Result (2026-11-27):** 441,481 ads, of which 14,350 by occupation and 17,622 by title (+7.8% over the field
  alone; 5.7% of 2016 ads, 10.3% of 2026). Dedup keeps the Data/IT-field copy of a repost group, so labelled ads
  keep their ids; all evals unchanged (`evals/results.md`).

### C30. Skill categories in `skill_trends` (Eduardo, 2026-11-27; answers C15's open question)

- **Decision:** `skill_trends` takes `categories` next to `skills` (1-5 series in all). A category counts an ad
  once when it names any of the category's skills (`skills.yaml` `category`), so "LLM skills" is one series instead
  of five skills an assistant would wrongly add up. `list_dimensions(kind="categories")` lists them with their skills;
  `resolve_terms(kind="category")` resolves them (exact name only, like skills).
- **Why:** the headline findings are about groups (LLM / agent skills in Stockholm ads: 0.4% in 2023, 7.0% in 2026;
  "Large language models" alone 2.9%). Categories already existed (C15), so no new data.
- **Known limit:** broad categories such as `practice` (55 unrelated skills) give totals that mean little; the
  methodology resource says so. The working-hours filter (C10) stays out.

### C31. Checkpoint 5 set-up: questions, models, harness, targets (Eduardo, 2026-11-27, before any measurement)

- **Questions:** the 40 in `evals/agent_questions.yaml` (single skill, comparisons, categories, filters,
  robustness, out of scope), drafted by Claude and approved by Eduardo.
- **Models:** Claude Haiku 5.5, GPT-6 Luna, gpt-oss-120b (open-weight), Qwen 3.7 Flash (open-weight), via
  OpenRouter, each with its default reasoning setting. Spend cap $2 for the checkpoint.
- **Harness:** a small Python harness (`evals/agent_eval.py`): each question asked cold with the server's tools and
  instructions; tool calls run on the real server in-process; transcripts cached. Promptfoo rejected: it needs
  Node, and the number check needs custom code either way.
- **Targets (for the best model; all four reported):** tool choice ≥ 95% of questions, arguments ≥ 90%, number
  fidelity (every number in the answer found in a tool result) ≥ 95% of answers. The `say` items are read and
  reported per model, without a target.

### C32. Tool fixes from the agent eval (2026-11-27; Checkpoint 5)

- **Changed because models failed on them** (`evals/results.md`, Agent tool use): a misspelled error message
  (`kind='industrys'`); English search terms for the 12 Data/IT occupation groups and 18 SNI divisions (Claude's
  translations of the Swedish taxonomy names, used only for matching, never shown as official names); the most
  common options named when nothing matches; one value accepted where a list is expected and the reverse, with
  "one region per call" instead of a validation dump; clear messages for more than 5 items or no skill; a warning
  when an employer filter matches several names; everyday words for seniority levels ("thesis", "entry level").
- **Not changed:** the question set and its expectations (approved before measuring, C31), and the harness's
  8-turn limit, which two models hit on Norrland by querying five counties one by one.
- **Result:** GPT-6 Luna meets every C31 target in the final run (tool choice 100%, arguments 98%, strict number
  fidelity 95%); after reading the flagged numbers no model gave a wrong number in that run.

### C33. Checkpoint 6: how deployment and the weekly refresh work (2026-11-30)

- **Data file, one code path (`data.py`):** `SE_JOBMARKET_DB` (local file) > `SE_JOBMARKET_DATA_VERSION` (pinned, Cloud
  Run) > latest version, checked at most once a day. Versions are `<data_as_of>-<sha8>` folders in the public bucket,
  each with a manifest (sha256, size, row counts); `latest.json` (no-cache) points at the newest. Downloads are
  verified and renamed into place. Public bucket over HTTPS, not the runtime service account, so local and hosted
  users share the same code.
- **Refresh runs in GitHub Actions from a private build bucket**, not from the 9.6 GB of raw archives: the filtered
  archive Parquets and the JobTech tags (~500 MB, with ad text, private) are the state; each run re-fetches only the
  API tail, tags only new ads, and saves the state after a successful run. `publish.py` validates before anything is
  uploaded: exact schema (no text can leak), ≥ 1,000 ads in every complete month, ≥ 90% of ads with a skill, no more
  than 2% fewer ads than the served version, newer data, at most 7 days old. Order: upload the version, deploy a
  revision pinned to it, smoke test, then move `latest.json`.
- **Hosted server:** stateless Streamable HTTP, at most 2 instances, per-IP limit of 60 requests a minute in memory
  (per instance, so up to 2x), JSON logs of tool name, arguments, duration and failure; no IPs, uvicorn's access log
  off. No Langfuse (Eduardo, 2026-11-30): the server makes no LLM calls to trace.
- **Terraform does not manage the image or the data-version env** (`ignore_changes`): the workflows set them, and
  Terraform must not undo a release or a rollback.
- **Budget alert 100 SEK**, about the decided $10: the billing account is in kronor, and a budget must use its currency.
- **MCP Registry:** listed as a PyPI package (stdio) and, once live, the hosted URL; `server.json` version set from
  the release tag.

### C34. Region: Stockholm (`europe-north2`) instead of Finland; MIT licence (Eduardo, 2026-11-30)

- **Region:** no reason was recorded for Finland (row 22), and Eduardo prefers Stockholm for a product about the
  Swedish market. Checked before anything was created: Cloud Run (same price tier, Tier 1), Artifact Registry and
  Cloud Storage are all available there, and the Terraform plan is the same in both regions.
- **Cost of the choice:** Cloud Run's built-in custom domain mapping is not offered in Stockholm. v1 uses the
  `run.app` address, so it does not matter yet. Storage prices were not compared.
- **Licence:** MIT for the code. The job ads keep their own licence (CC0).
