# Eval results

One row per run. Codes such as C16 are entries in the internal decision log. Skill metrics are micro-averaged over (ad, skill) pairs.

- **P**: share of predicted skills that the labels contain.
- **R**: recall over labels that map to a dictionary skill. Optimistic by construction: labels are mapped to skills
  with the same matcher as layer 2.
- **R_all**: recall over all labels, including those outside the dictionary. **This is the headline recall**, because
  no layer 1–2 system can find a skill the dictionary lacks.

## Skill extraction

| Date | Git | Change | Labels | System | P | R | R_all | Pred / gold / outside |
|---|---|---|---|---|---|---|---|---|
| 2026-11-18 | 8e9f416 + uncommitted | Baseline: layers 1–2, `skills.yaml` v1 | 40 human test ads (C12) | tags (layer 1) | 85.0% | 73.4% | 45.8% | 153 / 177 / 107 |
| 2026-11-18 | 8e9f416 + uncommitted | Baseline: layers 1–2, `skills.yaml` v1 | 40 human test ads (C12) | dictionary (layer 2) | 83.7% | 95.5% | 59.5% | 202 / 177 / 107 |
| 2026-11-18 | 8e9f416 + uncommitted | Baseline: layers 1–2, `skills.yaml` v1 | 40 human test ads (C12) | tags + dictionary | 82.8% | 95.5% | 59.5% | 204 / 177 / 107 |
| 2026-11-18 | 8e9f416 + uncommitted | `skills.yaml` v2 draft (359 skills, from discovery ads) | 40 human test ads (C12) | tags (layer 1) | 79.9% | 68.8% | 50.5% | 179 / 208 / 75 |
| 2026-11-18 | 8e9f416 + uncommitted | `skills.yaml` v2 draft (359 skills, from discovery ads) | 40 human test ads (C12) | dictionary (layer 2) | 79.3% | 92.3% | 67.8% | 242 / 208 / 75 |
| 2026-11-18 | 8e9f416 + uncommitted | `skills.yaml` v2 draft (359 skills, from discovery ads) | 40 human test ads (C12) | tags + dictionary | 78.9% | 93.3% | 68.6% | 246 / 208 / 75 |
| 2026-11-18 | 8e9f416 + uncommitted | `skills.yaml` v2 approved (C13) | 40 human test ads (C12) | tags (layer 1) | 80.4% | 69.2% | 50.9% | 179 / 208 / 75 |
| 2026-11-18 | 8e9f416 + uncommitted | `skills.yaml` v2 approved (C13) | 40 human test ads (C12) | dictionary (layer 2) | 79.7% | 92.3% | 67.8% | 241 / 208 / 75 |
| 2026-11-18 | 8e9f416 + uncommitted | `skills.yaml` v2 approved (C13) | 40 human test ads (C12) | tags + dictionary | 79.2% | 93.3% | 68.6% | 245 / 208 / 75 |
| 2026-11-19 | 8e9f416 + uncommitted | `skills.yaml` v2 | 40 test ads, judged pool (C16, final) | tags (layer 1) | 89.4% | 67.5% | 46.9% | 179 / 237 / 104 |
| 2026-11-19 | 8e9f416 + uncommitted | `skills.yaml` v2 | 40 test ads, judged pool (C16, final) | dictionary (layer 2) | 88.0% | 89.5% | 62.2% | 241 / 237 / 104 |
| 2026-11-19 | 8e9f416 + uncommitted | `skills.yaml` v2 | 40 test ads, judged pool (C16, final) | tags + dictionary | 87.3% | 90.3% | 62.8% | 245 / 237 / 104 |
| 2026-11-19 | 8e9f416 + uncommitted | `skills.yaml` v3 (C18) | 40 test ads, judged pool (C16, final) | tags (layer 1) | 88.6% | 67.2% | 48.7% | 185 / 244 / 93 |
| 2026-11-19 | 8e9f416 + uncommitted | `skills.yaml` v3 (C18) | 40 test ads, judged pool (C16, final) | dictionary (layer 2) | 86.9% | 89.3% | 64.7% | 251 / 244 / 93 |
| 2026-11-19 | 8e9f416 + uncommitted | `skills.yaml` v3 (C18) | 40 test ads, judged pool (C16, final) | tags + dictionary | 86.3% | 90.2% | 65.3% | 255 / 244 / 93 |
| 2026-11-19 | 8e9f416 + uncommitted | `skills.yaml` v4 (C19) | 40 test ads, judged pool (C16, final) | tags (layer 1) | 88.6% | 66.9% | 48.7% | 185 / 245 / 92 |
| 2026-11-19 | 8e9f416 + uncommitted | `skills.yaml` v4 (C19) | 40 test ads, judged pool (C16, final) | dictionary (layer 2) | 86.6% | 89.4% | 65.0% | 253 / 245 / 92 |
| 2026-11-19 | 8e9f416 + uncommitted | `skills.yaml` v4 (C19) | 40 test ads, judged pool (C16, final) | tags + dictionary | 86.0% | 90.2% | 65.6% | 257 / 245 / 92 |

Notes on the 2026-11-18 baseline:
- This is measured on the human labels directly. The ~1,000 machine-labelled ads (DECISIONS C5) don't exist yet, so
  there is no labeler error to report.
- 40 ads and 284 labels: each number has roughly ±5–7 points of sampling uncertainty.
- Adding tags to the dictionary finds 2 more skills and costs precision. Layer 1 earns its place only if a later run
  shows it adds recall.

Notes on the v2 draft:
- Built from the labeler's labels on 506 discovery ads only, never from eval or test ads. Noisy entries were removed
  by checking layer-2 hits against those labels, too.
- "Gold" grows from 177 to 208 because more of the human labels now map to a dictionary skill; the human labels
  themselves didn't change.
- Precision is measured against human labels that are less detailed than the labeler's; the adjudication step
  (DECISIONS C5/C13) will show how much of the gap is real.
- Some v1 skills are also often matched in text about the company rather than the job (UX, telecom, cloud: 16–29% of
  their discovery-ad hits confirmed by the labeler). A word list can't separate the two; this is a limit of layer 2.

## Baseline on the 1,012 machine-labelled eval ads (Checkpoint 2 exit, DECISIONS C5, C17)

Labels: DeepSeek V4.1 Flash, prompt `6643b8e5`, on 46 ads per (year, language), 2016–2026, sv/en; none of them used
to build the dictionary. Dictionary `skills.yaml` v4 (369 skills). **Labeler error** on the judged pool (40 test ads):
P 95.0% / R 88.1% on labels that map to a dictionary skill; P 50.0% / R 71.0% outside it. So P below is understated
(~12% of real dictionary skills are missing from the labels), and R_all is understated; **R_all\*** weights
out-of-dictionary labels by the labeler's 50% precision on them.

| Date | Git | Ads | System | P | R | R_all | R_all* | Pred / gold / outside |
|---|---|---|---|---|---|---|---|---|
| 2026-11-19 | 8e9f416 + uncommitted | all 1,012 | tags (layer 1) | 85.5% | 68.1% | 40.4% | 50.7% | 4435 / 5571 / 3811 |
| 2026-11-19 | 8e9f416 + uncommitted | all 1,012 | dictionary (layer 2) | 83.4% | 91.7% | 54.5% | 68.3% | 6124 / 5571 / 3811 |
| 2026-11-19 | 8e9f416 + uncommitted | all 1,012 | tags + dictionary | 82.8% | 92.2% | 54.8% | 68.7% | 6206 / 5571 / 3811 |
| 2026-11-19 | 8e9f416 + uncommitted | 506 sv | tags (layer 1) | 85.8% | 68.6% | 41.4% | 51.6% | 2043 / 2556 / 1678 |
| 2026-11-19 | 8e9f416 + uncommitted | 506 sv | tags + dictionary | 84.0% | 91.1% | 55.0% | 68.6% | 2771 / 2556 / 1678 |
| 2026-11-19 | 8e9f416 + uncommitted | 506 en | tags (layer 1) | 85.2% | 67.6% | 39.6% | 50.0% | 2392 / 3015 / 2133 |
| 2026-11-19 | 8e9f416 + uncommitted | 506 en | tags + dictionary | 81.8% | 93.2% | 54.6% | 68.8% | 3435 / 3015 / 2133 |

Per year (92 ads each; ±7–10 points per cell), tags alone → tags + dictionary:

| Year | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| R, tags | 74.0% | 73.4% | 71.2% | 72.8% | 72.4% | 65.2% | 67.6% | 64.4% | 65.5% | 62.3% | 56.2% |
| R, tags + dictionary | 92.0% | 91.9% | 91.5% | 92.9% | 92.3% | 91.3% | 93.3% | 91.3% | 94.3% | 93.7% | 90.6% |
| R_all\*, tags | 55.9% | 57.0% | 54.8% | 58.7% | 57.2% | 47.4% | 50.1% | 48.1% | 46.8% | 41.2% | 39.1% |
| R_all\*, tags + dictionary | 69.5% | 71.3% | 70.5% | 75.0% | 72.9% | 66.4% | 69.1% | 68.2% | 67.4% | 61.9% | 63.0% |
| P, tags + dictionary | 84.6% | 85.8% | 84.7% | 78.5% | 85.4% | 84.7% | 79.5% | 81.5% | 82.5% | 80.4% | 82.7% |

Findings:
- **JobTech tags lose recall over time**: 74% of dictionary skills in 2016 ads, 56% in 2026 (R_all\* 56% → 39%). A
  tags-only trend would understate newer skills, which is the risk the layered design exists for.
- **The dictionary holds recall flat** (90.6–94.3% every year). What it can't cover grows: out-of-dictionary labels go
  from ~3.6 per ad (2016) to ~4.9 (2026), so R_all\* falls to 62–63% in 2025–2026. That gap is layer 3's target.
- **Layer 1 adds ~0.5 points of R for ~0.6 points of P** on top of the dictionary. It still hasn't earned its place;
  its confidence and per-skill value are looked at with layer 3 (Checkpoint 3).
- R is optimistic by construction (labels are mapped with the layer-2 matcher); R_all\* is the honest headline.
- Swedish and English ads score the same within noise.

## Automatic labeler: agreement with the human labels (DECISIONS C5, C6, C14)

Targets (C6, on the 40 test ads): skill precision ≥ 90%, skill recall ≥ 85%, seniority accuracy ≥ 85%. Prompt
version `5f07a698`: guide + canonical names + precision rules + "split lists"; reasoning off. Skill labels are compared
on dictionary skills (`skills.yaml` v2), or, outside it, by text that tolerates spelling and word endings.

| Date | Git | Labels | Model | P | R | Seniority | Languages | Cost |
|---|---|---|---|---|---|---|---|---|
| 2026-11-18 | 8e9f416 + uncommitted | 10 dev ads (prompt tuned on these) | deepseek/deepseek-v4.1-flash | 68.5% | 100.0% | 100% | 80% | $0.007 |
| 2026-11-18 | 8e9f416 + uncommitted | 10 dev ads (prompt tuned on these) | anthropic/claude-haiku-5.5 | 69.2% | 93.8% | 100% | 90% | $0.007 |
| 2026-11-18 | 8e9f416 + uncommitted | 10 dev ads (prompt tuned on these) | openai/gpt-6-luna | 67.7% | 92.3% | 100% | 90% | $0.003 |
| 2026-11-18 | 8e9f416 + uncommitted | 40 test ads, human labels only | deepseek/deepseek-v4.1-flash | 77.5% | 89.8% | 87.5% | 97.5% | $0.021 |
| 2026-11-18 | 8e9f416 + uncommitted | 40 test ads, human labels only | anthropic/claude-haiku-5.5 | 82.2% | 83.3% | 80.0% | 87.5% | $0.024 |
| 2026-11-18 | 8e9f416 + uncommitted | 40 test ads, human labels only | openai/gpt-6-luna | 79.3% | 86.1% | 85.0% | 95.0% | $0.009 |
| 2026-11-19 | 8e9f416 + uncommitted | 40 test ads, human + accepted (38 of 119 accepted) | deepseek/deepseek-v4.1-flash | 85.9% | 88.3% | 87.5% | 97.5% | $0.021 |
| 2026-11-19 | 8e9f416 + uncommitted | 40 test ads, human + accepted (38 of 119 accepted) | anthropic/claude-haiku-5.5 | 86.6% | 78.3% | 80.0% | 87.5% | $0.024 |
| 2026-11-19 | 8e9f416 + uncommitted | 40 test ads, human + accepted (38 of 119 accepted) | openai/gpt-6-luna | 85.6% | 82.2% | 85.0% | 95.0% | $0.009 |
| 2026-11-19 | 8e9f416 + uncommitted | 40 test ads, human + accepted | vote 2 of 3 (DeepSeek, Haiku, Luna) | 88.2% | 79.5% | 87.5% | 97.5% | $0.054 |
| 2026-11-19 | 8e9f416 + uncommitted | 40 test ads, human + accepted | vote 3 of 3 (DeepSeek, Haiku, Luna) | 94.2% | 66.3% | 87.5% | 97.5% | $0.054 |
| 2026-11-19 | 8e9f416 + uncommitted | 40 test ads, human + accepted | vote 2 of 2 (DeepSeek, Luna) | 90.8% | 74.4% | 87.5% | 97.5% | $0.030 |
| 2026-11-19 | 8e9f416 + uncommitted | 40 test ads, human + accepted | vote 2 of 2 (DeepSeek, Haiku) | 92.6% | 70.8% | 87.5% | 97.5% | $0.045 |
| 2026-11-19 | 8e9f416 + uncommitted | 40 test ads, human + accepted | vote 2 of 2 (Haiku, Luna) | 92.6% | 69.6% | 80.0% | 87.5% | $0.033 |

Notes:
- The test run is a single run per model with the prompt frozen; nothing was changed after seeing it.
- Precision against the human labels undercounts, because the models are more detailed than the human labels. The
  135 model-only skills on the test ads are being adjudicated by Eduardo; rows "human + accepted" follow.
- Model selection happens on these 40 ads (only 10 dev ads), so the chosen model's numbers are slightly optimistic.

Pooled reference (DECISIONS C16): every label from Eduardo or DeepSeek on the 40 test ads, judged under the tightened
guide (prompt `21749f8c` + quote fixes); 38 DeepSeek-only skills accepted, 70 rejected, 5 of Eduardo's labels dropped.

| Date | Git | Labels | Model | Part | P | R | Seniority | Languages | Cost |
|---|---|---|---|---|---|---|---|---|---|
| 2026-11-19 | 8e9f416 + uncommitted | 40 test ads, judged pool | deepseek/deepseek-v4.1-flash | all labels (378) | 80.2% | 91.4% | 95.0% | 95.0% | $0.025 |
| 2026-11-19 | 8e9f416 + uncommitted | 40 test ads, judged pool | deepseek/deepseek-v4.1-flash | in dictionary (233) | 94.8% | 91.1% | | | |
| 2026-11-19 | 8e9f416 + uncommitted | 40 test ads, judged pool | deepseek/deepseek-v4.1-flash | outside dictionary (145) | 52.4% | 82.2% | | | |
| 2026-11-19 | 8e9f416 + uncommitted | 40 test ads, final pool (all rounds), v3 | deepseek/deepseek-v4.1-flash (rule 2 fix, C18) | all labels (376) | 79.8% | 86.7% | 87.5% | 92.5% | $0.025 |
| 2026-11-19 | 8e9f416 + uncommitted | 40 test ads, final pool (all rounds), v3 | deepseek/deepseek-v4.1-flash (rule 2 fix, C18) | in dictionary (238) | 95.0% | 88.1% | | | |
| 2026-11-19 | 8e9f416 + uncommitted | 40 test ads, final pool (all rounds), v3 | deepseek/deepseek-v4.1-flash (rule 2 fix, C18) | outside dictionary (138) | 50.0% | 71.0% | | | |

- The precision gap is outside the dictionary: about half of DeepSeek's out-of-dictionary labels are generic words or
  business skills the guide excludes. Dropping the guide's explicit exclusion words in code would only raise P to 82.6%
  (R 90.5%), so it was not adopted.
- The extraction eval's P and R only use labels that map to a dictionary skill, where DeepSeek meets the C6 targets.
  R_all also counts out-of-dictionary labels, so with machine labels it is underestimated.

- Adjudication (2026-11-19): Eduardo judged the 119 model-only skills on the test ads (one entry per skill per ad,
  however the models named it), with a review by Claude against the guide that he accepted. 38 were accepted.
- No single model or vote meets both skill targets. A vote trades recall for precision (seniority and languages come
  from a majority, so they barely move). Next escalation step (C6): one stronger model.
- Final pool (2026-11-19): decisions from all adjudication rounds (65 model-found skills accepted, 146 rejected,
  5 of Eduardo's labels dropped). Round 2's pool had lost round-1 decisions on skills DeepSeek no longer found, so its
  recall (91.4%) was optimistic; the final-pool rows replace it. C6 is judged on dictionary-mapped labels (C17): met.
- v2 and v3 are scored on the same final pool, each mapping the labels with its own dictionary (so "gold" differs).
  v3 moves R_all +2.5 points for -1.1 points of P; layer 1 (tags) still adds ~1 point of R for ~0.6 points of P.
- Seniority 95.0% → 87.5% between prompts `4272513d` and `6643b8e5` (only rule 2 changed, not the seniority rules):
  3 ads got worse and 1 better (ads 15, 21, 22, 40 vs 37). This is run-to-run variation of the model (one run per prompt,
  no fixed sampling), worth ±7 points on 40 ads; the eval ads are labelled once and cached, so their labels don't drift.

## Seniority

Rules: `pipeline/seniority.py`, the guide's seniority table applied literally (title wins; lowest level accepted;
years by their minimum; numbers above 12 ignored as company history; "senior" counts in the title only). Tuned on the
506 discovery ads only (dev). "Labelled" = accuracy on the ads the rules don't leave `unknown`; the rest go to the LLM.

| Date | Git | Ads | Reference | System | Accuracy | Accuracy when labelled | Unknown (system / ref) |
|---|---|---|---|---|---|---|---|
| 2026-11-19 | 6c77d42 + uncommitted | 506 discovery (dev, tuned on) | DeepSeek | rules | 78.1% | 80.2% | 48.0% / 39.7% |
| 2026-11-19 | 6c77d42 + uncommitted | 1,012 eval | DeepSeek | rules | 77.7% | 77.5% | 47.7% / 41.0% |
| 2026-11-19 | 6c77d42 + uncommitted | 40 human test ads | Eduardo | rules | 90.0% | 90.9% | 45.0% / 40.0% |
| 2026-11-19 | 6c77d42 + uncommitted | 1,012 eval | DeepSeek, relabelled under C22/C23 (seniority-only, $0.15) | rules C22 + C23 | 86.2% | 89.1% | 44.0% / 38.4% |
| 2026-11-19 | 6c77d42 + uncommitted | 1,012 eval | DeepSeek, relabelled under C24 ($0.16) | rules C24 | 84.9% | 85.9% | 44.0% / 39.7% |
| 2026-11-19 | 6c77d42 + uncommitted | 40 human test ads (2 labels updated, C24) | Eduardo | rules C24 | 95.0% | 92.3% | 35.0% / 35.0% |
| 2026-11-19 | 6c77d42 + uncommitted | 40 human test ads (4 labels updated: 23, 48, 25, 45) | Eduardo | rules C24 | 100.0% | 100.0% | 35.0% / 35.0% |

- The rules agree more with the human labels (90.0%) than DeepSeek's seniority does (87.5%, same 40 ads), so on the
  eval ads part of the rules' "errors" are DeepSeek's: on the dev ads it leaves "Expert" titles `unknown`, labels some
  "Senior …" titles `mid`, and reads "2–5 års" as `mid` (the guide: the minimum wins).
- Most errors on the eval ads are ads the rules leave `unknown` while DeepSeek labels them (27 junior, 22 mid, 54 senior
  of 1,012): that is the LLM's job in rules + LLM.

Judging of 50 random eval ads where the old rules and DeepSeek disagreed (DECISIONS C21, C22). Truth: Eduardo's
answer where given (23 before the rule revision, 10 spot-checks after), else an independent judge (Claude Sonnet 5.5,
blind: guide's seniority section + the ad; $0.29). **Judge vs Eduardo: 25 of 33 agree (76%).** DeepSeek's labels
here are from the old rules.

| Date | Git | Ads | Rules version | Rules right | DeepSeek (old rules) right |
|---|---|---|---|---|---|
| 2026-11-19 | 6c77d42 + uncommitted | 23 judged before C22 (rules revised on them: not clean) | C22 | 21 (91%) | 13 (57%) |
| 2026-11-19 | 6c77d42 + uncommitted | 27 judged after C22 (**clean**) | C22 | 15 (56%) | 16 (59%) |
| 2026-11-19 | 6c77d42 + uncommitted | 27 (no longer clean: fixes found on them) | C22 + fixes | 20 (74%) | 16 (59%) |

- Fixes after the clean measurement: "en / a senior …" describes the role; director / direktör in the title is senior
  (both Eduardo); ranges in words ("two to five"), "a minimum of N years working", "a couple of years" / "ett par
  års", "direkt från högskola". The real check is C21 on the 1,012 eval ads and the 40 human test ads, relabelled
  under the revised guide.
- Three of Eduardo's answers contradict the revised rules (ads 08, 15, 21); open.
- Revised rules against DeepSeek relabelled under the same guide: 86.2% (was 77.7% with the old rules and labels).
  Most of the rise is the reference now following the same rules; the rest is the rule fixes. Remaining misses are
  mostly ads the rules leave `unknown` that DeepSeek labels (14 junior, 19 mid, 40 senior of 1,012): the LLM's job.

## Layer 3 (Checkpoint 3)

`evals/layer3_eval.py`: the candidate model gets the labeler's prompt on the eval ads layers 1-2 leave thin (fewer
than N skills); only its dictionary-mapped skills are added; its seniority is used only where the rules say `unknown`.
Reference as in C20 / C25 (DeepSeek on the 1,012 eval ads; judged pool on the 40 test ads).

| Date | Git | System | N | P | R | R_all\* | Worst year R_all\* | Pool P | Seniority acc | Unknown | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-11-19 | d61bf20 + uncommitted | layers 1-2 + Qwen 3.5 Flash | 2 | 82.8% | 92.3% | 68.8% | 2025 61.9% | 86.0% | 84.7% | 43.0% | **357 of 533 calls broke the JSON schema** (bare numbers, nulls; one provider, Alibaba); scored on the 176 that didn't |
| 2026-11-19 | d61bf20 + uncommitted | layers 1-2 + Qwen 3.5 Flash | 5 | 82.6% | 92.6% | 69.0% | 2025 62.3% | 86.0% | 83.5% | 41.1% | same run; $0.00073 per usable ad incl. failed calls |
| 2026-11-19 | d61bf20 + uncommitted | layers 1-2 + a **perfect** layer 3 (adds exactly the reference's dictionary skills and seniority) | 5 | 83.2% | 95.1% | 70.9% | | | 88.7% | 40.1% | ceiling, no LLM |
| 2026-11-19 | d61bf20 + uncommitted | same ceiling, layer 3 on every ad | all | 83.9% | 100% | 74.5% | | | 92.1% | 36.8% | ceiling, no LLM |

- **The C20 skill targets can't be reached by a dictionary-only layer 3.** Layer 2 already finds 92% of the
  reference's dictionary skills; R_all\* is held down by the 3,811 reference labels outside the dictionary (vs 5,571
  inside), which layer 3 may not add. Even perfect on every ad it reaches 74.5% (target 80%).
- Seniority: a perfect layer 3 on the thin ads (N=5) only just meets C25 (88.7%, 40.1%); on every rules-`unknown` ad
  it would reach 92.1% / 36.8%.

## Seniority, rules only (C26)

Dev set changed to the 2,002 second-round discovery ads, labelled by DeepSeek under the current guide ($1.01; the same
run feeds dictionary v5). Rules tuned on dev only: "5 or more years", "more than N years", "N up to M years",
"years of experience: N", "flerårig" (= "flera års", mid), "Experienced" in the title (= "erfaren"), and the title
word "erfaren" no longer matching "erfarenhet". Most remaining dev misses are DeepSeek breaking the guide
("experienced" in the text as senior, "3+ years" as senior, "Senior …" titles left unknown).

| Date | Git | Ads | Reference | Rules | Accuracy | Accuracy when labelled | Unknown (rules / ref) |
|---|---|---|---|---|---|---|---|
| 2026-11-26 | d61bf20 + uncommitted | 2,002 discovery2 (dev, before tuning) | DeepSeek, current guide | C24 | 81.4% | 79.7% | 45.8% / 44.5% |
| 2026-11-26 | d61bf20 + uncommitted | 2,002 discovery2 (dev, tuned on) | DeepSeek, current guide | C24 + fixes | 82.0% | 78.8% | 44.1% / 44.5% |
| 2026-11-26 | d61bf20 + uncommitted | 1,012 eval | DeepSeek, relabelled under C24 | C24 + fixes | **86.2%** | 86.2% | **42.7%** / 39.7% |
| 2026-11-26 | d61bf20 + uncommitted | 40 human test ads | Eduardo | C24 + fixes | 100% | 100% | 35.0% / 35.0% |

C26 targets (accuracy ≥ 85%, unknown ≤ 44%): **met**. Full corpus (408,758 ads): unknown 43.8%, senior 23.3%,
mid 20.1%, junior 11.8%, student 1.1%.

## Industry (SNI) join

SCB bulk file `scb_bulkfil_JE_20261109T095354_99.txt`, primary SNI (`Ng1`), joined on org nr. Ads with an SNI:
2016–2019 0% (no org nr), 2020 1.1%, 2021 95.6%, 2022 96.3%, 2023 97.9%, 2024 99.1%, 2025 99.3%, 2026 99.7%. The
older years match less because the register is a current snapshot (closed companies drop out).

## Dictionary v5 (C26, C27): skill targets

`skills.yaml` v5 (453 skills, +84 and 11 alias extensions) from DeepSeek's labels of the 2,002 second-round
discovery ads; Eduardo accepted all 96 candidates, including the 29 borderline ones (50–66% confirmed). Measured once,
against targets agreed before measuring (C26: R_all\* ≥ 72% with P ≥ 80%; judged-pool P ≥ 85%).

| Date | Git | Ads | System | P | R | R_all | R_all* | Pred / gold / outside |
|---|---|---|---|---|---|---|---|---|
| 2026-11-26 | d61bf20 + uncommitted | all 1,012 | tags (layer 1) | 85.4% | 66.2% | 41.4% | 51.0% | 4560 / 5879 / 3513 |
| 2026-11-26 | d61bf20 + uncommitted | all 1,012 | dictionary (layer 2) | 82.9% | 91.5% | 57.3% | 70.5% | 6491 / 5879 / 3513 |
| 2026-11-26 | d61bf20 + uncommitted | all 1,012 | tags + dictionary | **82.3%** | 92.0% | 57.6% | **70.9%** | 6575 / 5879 / 3513 |
| 2026-11-26 | d61bf20 + uncommitted | 506 sv | tags + dictionary | 83.6% | 90.9% | 57.5% | 70.4% | 2911 / 2678 / 1558 |
| 2026-11-26 | d61bf20 + uncommitted | 506 en | tags + dictionary | 81.2% | 92.9% | 57.7% | 71.2% | 3664 / 3201 / 1955 |
| 2026-11-26 | d61bf20 + uncommitted | 40 test ads, judged pool | tags + dictionary | **84.9%** | 90.0% | 67.0% | | 265 / 250 / 86 |

Per year, tags + dictionary R_all\*: 2016 72.0%, 2017 72.6%, 2018 72.5%, 2019 77.0%, 2020 75.0%, 2021 68.2%,
2022 71.2%, 2023 70.8%, 2024 69.4%, 2025 64.5%, 2026 65.4%.

- **P ≥ 80%: met** (82.3%). **R_all\* ≥ 72%: missed** (70.9%; v4 68.7%). **Pool P ≥ 85%: missed by 0.1 point**
  (84.9%, 225 of 265; v4 86.0%, 221 of 257): v5 added 8 predictions on the 40 test ads, 4 of them confirmed.
- Why R_all\* stops here: the 3,513 reference labels still outside the dictionary are a long tail, 2,397 distinct
  terms; 55% of those labels are a term found in only one of the 1,012 ads, 82% in four or fewer. The most frequent
  ones are the generic terms the C18 bar keeps out (software development 37, troubleshooting 37, automation 30,
  testing 29, programming 27). Another discovery round would add little; the newest years (2025–26) gain least.
- Not tuned further: the eval and test ads were used only for this one measurement.

## Re-ingestion with the C29 scope (2026-11-27)

441,481 ads (was 408,758): Data/IT field 409,509, Data/IT occupations filed elsewhere 14,350, Data/IT titles in
other fields 17,622; added ads are 5.7% of 2016 and 10.3% of 2026. Dedup now keeps a repost group's Data/IT-field
copy, so every labelled ad keeps its id (2 of the 2,002 discovery2 ads are gone: closed API ads, refresh churn).
Evals rerun on the same labelled ads, all unchanged: skills on the 1,012 eval ads P 82.3% / R 92.0% / R_all\* 70.9%,
judged pool P 84.9%; seniority 86.2% (872 of 1,012). Corpus seniority unknown 44.3%. The added ads are not in any
eval set: their extraction and seniority quality is unmeasured.

## Agent tool use (Checkpoint 5, DECISIONS C31)

`evals/agent_eval.py` on the 40 approved questions (`evals/agent_questions.yaml`), each model asked cold over
OpenRouter with the server's tools and instructions; tools run on the real server. Targets (C31, agreed before
measuring; for the best model): tool choice ≥ 95%, arguments ≥ 90%, number fidelity ≥ 95%. Number fidelity is
**strict** (every number in the answer is in a tool result, up to the digits shown; calendar sums, shown arithmetic
and marked changes allowed) and, after reading every flagged number, **reviewed** (rounding within 5% and correct
arithmetic accepted; wrong numbers counted). The checker was tuned on 3 pilot questions (q01, q16, q33).

| Date | Git | Run | Model | Tool choice | Arguments | Numbers, strict | Numbers, reviewed | Must-say | Cost |
|---|---|---|---|---|---|---|---|---|---|
| 2026-11-27 | 2e3f07d + uncommitted | 1 (baseline) | Claude Haiku 5.5 | 100% | 98% | 75% | | | $0.062 |
| 2026-11-27 | 2e3f07d + uncommitted | 1 (baseline) | GPT-6 Luna | 100% | 95% | 98% | | | $0.032 |
| 2026-11-27 | 2e3f07d + uncommitted | 1 (baseline) | gpt-oss-120b | 98% | 90% | 75% | | | $0.053 |
| 2026-11-27 | 2e3f07d + uncommitted | 1 (baseline) | Qwen 3.7 Flash | 100% | 90% | 72% | | | $0.032 |
| 2026-11-27 | 2e3f07d + uncommitted | 2 (fixes A) | Claude Haiku 5.5 | 100% | 100% | 62% | 100% | 16/16 | $0.070 |
| 2026-11-27 | 2e3f07d + uncommitted | 2 (fixes A) | GPT-6 Luna | 100% | 98% | 88% | 100% | 14/16 | $0.033 |
| 2026-11-27 | 2e3f07d + uncommitted | 2 (fixes A) | gpt-oss-120b | 98% | 92% | 78% | 95% | 14/16 | $0.050 |
| 2026-11-27 | 2e3f07d + uncommitted | 2 (fixes A) | Qwen 3.7 Flash | 98% | 98% | 80% | 100% | 14/16 | $0.018 |

| 2026-11-27 | 2e3f07d + uncommitted | 3 (fixes B) | Claude Haiku 5.5 | 100% | 100% | 72% | 100% | 16/16 | $0.071 |
| 2026-11-27 | 2e3f07d + uncommitted | 3 (fixes B) | **GPT-6 Luna** | **100%** | **98%** | **95%** | 100% | 15/16 | $0.031 |
| 2026-11-27 | 2e3f07d + uncommitted | 3 (fixes B) | gpt-oss-120b | 100% | 95% | 75% | 100% | 15/16 | $0.049 |
| 2026-11-27 | 2e3f07d + uncommitted | 3 (fixes B) | Qwen 3.7 Flash | 98% | 95% | 68% | 100% | 16/16 | $0.022 |
- **Fixes A** (from run 1's tool errors): the misspelled `kind='industrys'` in an error message; English search
  terms for occupation groups and SNI divisions ("software developers", "IT consultancies", "staffing"); the most
  common options named when nothing matches; a single value accepted where a list is expected and the reverse,
  with "one region per call" instead of a validation dump; clear messages for > 5 items and for no skill.
- **Run 2 errors found by reading:** gpt-oss "≈30× (or 2,680 %)" (should be ~2,990%); gpt-oss shares written as
  percentages ("0.0875 %" for 8.75%). Run 1: Qwen invented "~70% of the quarter". Strict flags are mostly rounding
  without "about" ("2,300" for 2,351) and correct arithmetic the checker can't follow (Haiku pooled five Norrland
  counties itself, exactly right, and said so).
- **Must-say misses:** q27, three models don't say which employers "Volvo" covered (it matches 25 names, several
  companies); q39 Luna doesn't say the data is Platsbanken-only; q34 gpt-oss and Qwen run out of the harness's
  8 turns querying counties one by one (no answer).
- **Fixes B** (from run 2): a warning when the employer filter matches several names ("they may be different
  companies: say which were included"); everyday words for seniority levels in `skill_trends` and `resolve_terms`
  ("thesis" -> student, "entry level" -> junior), after gpt-oss looped trying to find "student/thesis".
- **Run 3 (final):** GPT-6 Luna meets all three targets, number fidelity even on the strict check. Reviewed: no
  wrong numbers from any model (every flagged number within 5% of a tool value or of a change between two, except
  3 from Haiku, read and correct: "do not sum to 100%", "under 2,500" for 2,306, a pooled Norrland total). Remaining
  misses: q10 "last three years", where Luna and Qwen start in 2024 (three calendar years; the question set wanted
  2023); gpt-oss forgets the devops category (q20) and the Uppsala filter (q28) and runs out of turns on Norrland
  (q34); Qwen answers Norrland with a clarifying question instead of a call (q34); Luna counts but doesn't name
  the 26 "Volvo" employers (q27).
- **Single runs vary:** each run draws new answers (no temperature), so the strict number score moves by up to ~10
  points between runs of the same model (Luna 98% -> 88% -> 95%). Total Checkpoint 5 spend: $0.53 (pilot $0.009,
  runs $0.18, $0.17, $0.17).

## Tags-alone baseline, checked again (Checkpoint 7, 2026-11-30)

Layer 1 ignores JobTech tags whose label is an exact-case dictionary term ("go", "excel", "spark": ambiguous in lower
case; 71 skills have such a term). So "tags alone" understates JobTech's own recall. Rescored on the same 1,012 eval ads
and labels, dictionary v5, git 5184dc6 + uncommitted, no LLM calls:

| Variant | Precision | Recall |
|---|---|---|
| Tags alone, as published | 85.4% | 66.2% |
| Tags alone, exact-case terms counted too | 80.4% | 70.5% |
| Tags + dictionary (served) | 82.3% | 92.0% |
| Tags + dictionary, exact-case tags counted too | 78.8% | 92.3% |

The served data stays as it is (+0.3 recall would cost 3.5 points of precision), but the comparison to quote is
**66-71% vs 92%**, not 66% vs 92%.
