# Checkpoint 0: Data spike report

Date: 2026-11-13. Scripts behind every number: `notebooks/checkpoint0/`. Raw downloads live in `data/spike/` (git-ignored).

## TL;DR

| Question | Answer |
|---|---|
| Format, filter | Yearly/quarterly JSONL in zip. Data/IT = `occupation_field.concept_id == "apaJ_2ja_LuF"`. Use the **enriched** files (`berikade/kompletta/*_beta1_jsonl.zip`) and the **`municipality_patched`** files for 2018–2019 |
| Data/IT ads 2016 → 2026-11-11 | **477k** API hits → **~405k** after version + repost dedup (estimate) |
| Served DuckDB size | **~32 MB** with JobTech tags only (measured 2.6 MB for 2025); < 100 MB with all layers. Far under 1 GB |
| JobTech tag coverage | 75–90% for established tools; **0% for LLM, GenAI, RAG, LangChain, LangGraph, PyTorch, Databricks, Snowflake, Airflow** (not in the vocabulary at all) |
| Industry (SNI) | **Go for 2021+ only** (99.3% match). Org numbers are absent from all 2016–2020 ads. Licence to confirm (see 4) |
| Ads newer than the archive | Historical API (closed ads) ∪ JobSearch (open ads), merged on `original_id`; tags via the JobAd Enrichments API |

## 1. Format and filtering

- Archive index: `https://data.jobtechdev.se/annonser/historiska/`. Raw files: `YYYY.jsonl.zip`. Enriched files (with
  `keywords.enriched.skill|occupation|trait|location`): `berikade/kompletta/YYYY_beta1_jsonl.zip` (0.65–1.4 GB each).
  1% samples: `berikade/exempel/`. Latest: `2026-Q3` (file dated 2026-10-06, so about one week after quarter end).
- One ad per line. Useful fields: `original_id`, `headline`, `description.text`, `publication_date`,
  `occupation[_group|_field]` (taxonomy concept ids), `employer.name|organization_number`,
  `workplace_address.region_code|municipality_code`, `detected_language`, `keywords.*`, `remote_work`, `experience_required`.
- **2018 and 2019 standard files have null `occupation_field/group`** (only a legacy occupation id). The
  `*_municipality_patched` variants fix it (99.8% filled). Use those.
- **Schema drifts across years** (e.g. `original_id` is int in 2018–2019 and string elsewhere; `must_have.*` is null before
  2021). Parse per file into an explicit schema; don't let DuckDB infer one schema across all years.
- `must_have.skills` / `nice_to_have.skills` (structured skills) are empty in ~100% of Data/IT ads. The only JobTech
  skill signal is `keywords.enriched.skill` (~10–15 strings per ad) plus the sparse `keywords.extracted.skill`.
- **`id` is a hash that differs between the archive and the APIs. `original_id` is the stable cross-source key.**
- Personal data: `application_contacts`, `employer.email`, `employer.phone_number` exist in the schema (empty in the
  archive samples, but present in the API schema). They are dropped at ingestion, as planned.

## 2. Data/IT ad counts and size

Counts from `historical.api.jobtechdev.se/search?occupation-field=apaJ_2ja_LuF&published-after=…&published-before=…&limit=0`:

| Year | All ads | Data/IT | Data/IT share | Est. after dedup (×0.85) |
|---|---:|---:|---:|---:|
| 2016 | 686,280 | 32,653 | 4.8% | 27.7k |
| 2017 | 714,513 | 37,349 | 5.2% | 31.7k |
| 2018 | 683,812 | 43,520 | 6.4% | 36.9k |
| 2019 | 642,449 | 42,910 | 6.7% | 36.4k |
| 2020 | 495,465 | 33,452 | 6.8% | 28.4k |
| 2021 | 734,784 | 53,851 | 7.3% | 45.7k |
| 2022 | 1,060,232 | 66,675 | 6.3% | 56.6k |
| 2023 | 1,030,963 | 59,581 | 5.8% | 50.6k |
| 2024 | 717,426 | 42,795 | 6.0% | 36.3k |
| 2025 | 622,086 | 38,879 | 6.2% | **33.0k (measured)** |
| 2026 (to 11 Nov) | 456,664 | 25,711 | 5.6% | 21.8k |
| **Total** | | **477,376** | | **~405k** |

The dedup factor was measured on the full 2025 file only and applied to the other years as an estimate:
- API → archive: 38,879 → 36,828 (−5.3%). The API returns several *versions* of the same ad (one sample day: 182 hits,
  171 unique `original_id`s, 170 in the archive).
- Archive → design dedup (same employer + headline + month): 36,828 → 33,018 (**−10.3%**). Ignoring the month removes
  26.8%, so cross-month reposts are common. The month rule from §5.1 is kept.
- 2025 slice: Stockholm county 38.1%, Västra Götaland 13.9%, no region 10.3%; language sv 67%, en 33%.

**Size:** a prototype served DB for 2025 (`ads` + `ad_skills` from enriched tags + `skills`; 33k ads, 414k skill rows,
9.2k distinct tag strings) is **2.6 MB**. Scaled to ~405k ads that is ~32 MB. Even if layers 2–3 triple `ad_skills`, it
stays under 100 MB, which is fine for cold starts and for a `uvx` first-run download.

## 3. JobTech skill-tag coverage

Proxy method: an ad "asks for" a tool if its text matches a word-boundary regex. Tag recall = share of those ads whose
JobTech skill tags contain it. This is not a gold label; the real labelled eval is Checkpoint 2.

| Tool | 2025 ads mentioning | tag recall | 2026-Q3 ads mentioning | tag recall | In tag vocab? |
|---|---:|---:|---:|---:|---|
| python | 3,826 | 87% | 765 | 89% | yes |
| sql | 3,391 | 84% | 659 | 88% | yes |
| azure | 4,461 | 84% | 897 | 86% | yes |
| kubernetes | 2,221 | 80% | 516 | 80% | yes |
| docker | 1,796 | 75% | 374 | 76% | yes |
| terraform | 658 | 85% | 212 | 81% | yes |
| dbt | 110 | 95% | 50 | 92% | yes |
| spark | 248 | 36% | 36 | 19% | yes |
| power bi | 195 | 50% | 31 | 23% | yes |
| databricks | 313 | **0%** | 103 | **0%** | **no** |
| snowflake | 220 | **0%** | 48 | **0%** | **no** |
| airflow | 98 | **0%** | 21 | **0%** | **no** |
| pytorch | 153 | **0%** | 31 | **0%** | **no** |
| llm | 238 | **0%** | 174 | **0%** | **no** |
| generative ai | 316 | **0%** | 110 | **0%** | **no** |
| rag | 82 | **0%** | 87 | **0%** | **no** |
| langchain | 47 | **0%** | 12 | **0%** | **no** |
| langgraph | 17 | **0%** | 10 | **0%** | **no** |
| ai agents / agentic | 130 | 3% | 201 | 5% | (generic "agent") |
| mcp | 25 | 76% | 40 | 70% | yes, but ambiguous |

- **50 random 2026-Q3 Data/IT ads:** 30 tool mentions, 16 caught by tags (**53%**). Misses include common tools too
  (kubernetes, terraform, azure, sql), not only new ones.
- `mcp` as a tag is ambiguous: 8 of 38 MCP mentions in 2026-Q3 are not Model Context Protocol (e.g. Microsoft Certified
  Professional). The layer-2 dictionary needs a context rule for it.
- **Conclusion:** the layered design is justified. Tags alone would show zero demand for the whole LLM/agent wave,
  which is exactly the trend the project is meant to show.

## 4. Industry (SNI) lookup: GO for 2021+, with changes

- **Source change (simpler than planned):** SCB publishes a free weekly **bulk file** of the company register as an EU
  high-value dataset: `https://vardefulla-datamangder.bolagsverket.se/scb/scb_bulkfil.zip` (71 MB zip, 1.83M legal units,
  tab-separated, Windows-1252). Columns include `PeOrgNr` (`16` + 10-digit org nr), `Namn`, `JurForm`, `Ng1..Ng5` (SNI 2025
  codes, e.g. `62100`). That makes the lookup a join, with no API key, certificate or rate limit. (The SCB API also became
  free on 2025-06-26, but it needs a personal key and allows 5 req/s.)
- **Match rate (2025 Data/IT, after dedup):** 32,896 / 33,018 ads have an org nr; **32,789 (99.3%) match an SNI code**;
  2,746 / 2,765 employers.
- **Blocker for 2016–2020:** `employer.organization_number` is empty in **every** ad before 2021, in both the raw and the
  enriched files. Name matching to SCB `Namn` reaches at most 56% (2016) to 81% (2020) of ads, without disambiguation.
  That is too fuzzy for a filter that must be traceable.
- **Caveats:**
  - **28% of 2025 Data/IT ads are posted by staffing/recruitment firms (SNI 78)**, plus 26% by IT consultancies (SNI 62).
    The SNI is the *advertiser's* industry, not the client's.
  - The file is a current snapshot. Companies that have since closed drop out, and an SNI may have changed over time.
- **Licence:** EU HVD rules (Reg. 2023/138) require CC BY 4.0 or more permissive, and SCB's own open statistics are
  CC BY. I could not read Bolagsverket's terms page (it shows a CAPTCHA). **You need to confirm the licence in a browser:**
  bolagsverket.se → "Värdefulla datamängder". We would ship only `org_nr → SNI code` (no names or addresses from SCB),
  with attribution in the methodology resource.

## 5. Ads newer than the archive

- The Historical **API** (`historical.api.jobtechdev.se`) is updated continuously (newest Data/IT ad: 2026-11-11), but it
  only contains ads **after they close**. JobSearch contains only **open** ads. Data/IT counts by publication week:

  | Week from | Historical API (closed) | JobSearch (open) |
  |---|---:|---:|
  | 2026-10-01 | 546 | 81 |
  | 2026-10-15 | 373 | 289 |
  | 2026-11-05 | 77 | 711 |

  So the tail = Historical API ∪ JobSearch, merged on `original_id`. API pagination caps at offset 2000, so fetch in
  daily windows (~100–200 Data/IT ads/day).
- **Neither API returns `keywords.enriched`.** The public **JobAd Enrichments API**
  (`jobad-enrichments-api.jobtechdev.se/enrichtextdocuments`, 100 ads/request) reproduces the archive tags with a
  `prediction >= 0.5` threshold: exact match on 34/50 ads, mean Jaccard 0.86. The archive was probably built with an
  older model.
- JobStream (`jobstream.api.jobtechdev.se/stream`) works too, but adds nothing over the two APIs above for our needs.

## 6. Findings that change the approved design (§5): proposals

| # | Finding | Proposed change |
|---|---|---|
| P1 | No org nr before 2021 | Industry filter **covers 2021+ only**. `skill_trends` returns a warning when `industry` is used with `from` < 2021. Employer filter matches **by name** (works for all years) with org nr where present. Name-based SNI backfill → v2 backlog |
| P2 | SCB bulk file exists | Use the **bulk file** instead of the SCB API (no key, reproducible, weekly). Store its date in `meta` |
| P3 | 28% of ads from staffing firms | Document it in the methodology resource; expose SNI at 2-digit level so "78 staffing" is visible, not hidden |
| P4 | Archive lags ~1 week per quarter; APIs have no tags | Weekly refresh = Historical API ∪ JobSearch for the tail + Enrichments API for layer-1 tags. When a new quarterly enriched archive appears, rebuild that quarter from it. `ad_skills.layer` records "jobtech_archive" vs "jobtech_api" |
| P5 | `id` is not stable across sources | Use `original_id` as the source key; `ad_id` in the served DB stays a compact integer |
| P6 | 2018–2019 standard files lack occupation fields | Download the `municipality_patched` variants for those years |

Open choice for P4: (a) archive tags where available + Enrichments API only for the tail (less work, two tag versions),
or (b) run the Enrichments API over all ~450k ads once (~4.5k requests) so layer 1 is one consistent model across all
years, which makes trends cleaner. I lean to (b) if a test run shows the API tolerates the load.
