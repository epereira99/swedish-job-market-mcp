# Swedish Data/IT job market: methodology and data dictionary

## Source and coverage

- **Ads:** Arbetsförmedlingen's open job ads (JobTech Historical Ads archive + JobSearch / Historical API for the
  newest ads), CC0, from January 2016.
- **Which ads:** Data/IT jobs, three ways (`included_by` at build time): the **Data/IT occupation field** (409,509
  ads); five Data/IT occupations the taxonomy files under other fields, e.g. "Dataingenjör" under engineering and
  "Dataanalytiker" under marketing (14,350); and ads in other fields whose **title names a Data/IT role**, such as
  "Senior Data Engineer" filed as a civil engineer (17,622). Tech management, tech sales, PhD and thesis ads are
  included; teaching jobs are not. The title rule is a word list, so it misses some jobs and lets in a few others.
- **One ad = one posting.** Reposts (same employer + headline in the same month) count once; 14.5% of the raw rows
  were removed this way. An ad posted in several counties counts once in each county's figures.
- **Platsbanken under-represents tech jobs.** Many employers post only on LinkedIn, Teamtailor or their own site, so
  the data shows **trends and shares, not market size**. Total ad volume also swings with the economy (COVID,
  hiring freezes), which is why `share` (ads with the skill / all ads matching the filters) is the headline metric.
- The latest period is partial: it runs up to `data_as_of`.

## Fields (served file)

| Field | Meaning |
|---|---|
| `month` | publication month |
| `region` | county (län), from the workplace address; 4.7% of ads have none and only count when no region filter is used |
| `occupation` | the JobTech occupation the employer chose (e.g. "Data scientist"), or its occupation group (SSYK 2012, e.g. 2512 "Mjukvaru- och systemutvecklare m.fl."). The Data/IT field has 106 occupations in 12 groups; ads let in by title bring others ("Doktorand", "Civilingenjör, konstruktion, elektronik"). Data engineers have no occupation of their own: they are filed as developers, database or data-warehouse specialists, or "Dataingenjör" |
| `employer` | the employer name as written in the ad; a filter matches every name containing the term |
| `industry` | the advertiser's SNI 2007 division (2 digits), from SCB's company register by org number |
| `seniority` | `student`, `junior`, `mid`, `senior` or `unknown` |

No ad text, contact persons, e-mails or phone numbers are served.

## Skill extraction

Two layers; an ad has a skill if either finds it.
1. **JobTech's own skill tags** (its enrichment API), mapped to the dictionary.
2. **A curated dictionary** (`skills.yaml`, 453 skills with Swedish and English aliases), matched on word boundaries
   in the headline and text, allowing Swedish endings and compounds ("Pythonutvecklare").

There is no LLM pass over the ads: every figure is deterministic SQL over these matches. Measured on 1,012 Data/IT-field
ads (the ads let in by occupation or title were not in the eval) labelled
by an LLM labeler (DeepSeek V4.1 Flash, stratified by year and language; dictionary v5): **precision 82.3%**,
**recall 92.0%** of the skills that are in the dictionary, and 70.9% of all skills once out-of-dictionary labels are
weighted by the labeler's measured precision on them. That last measure is lowest for the newest years (2025: 64.5%,
2026: 65.4%). JobTech's tags alone find far fewer: recall 66.2%. The labeler itself was checked against 40 ads
labelled by hand: 95% precision on dictionary skills.

What this means for trends: a skill's share is a slight undercount, roughly stable over time for established skills.
A skill can only be counted if it is in the dictionary; `list_dimensions(kind="skills")` lists them.

**Categories.** Every skill has one category (`llm`, `cloud`, `ml_ai`, `data`, `security`, ...). A category counts an ad
once when it names any of the category's skills, so its share is not the sum of its skills' shares. Broad categories
such as `practice` (Scrum, UML, design patterns, ...) mix unrelated skills, and their totals mean little.

## Seniority

Rules on the headline and text (title first, then "junior"/"senior" about the role, then years of experience: under
2 junior, 2-3 mid, 4+ senior). **44.3% of all ads stay `unknown`**; a seniority filter only counts the labelled ones.
Accuracy against the labeler on the 1,012 ads: 86.2%.

## Industry

SNI codes come from SCB's company register (an EU high-value dataset), joined on the employer's org number. **Only ads
from 2021 on have an org number**, so industry figures before 2021 are empty: 95.7% of 2021 ads get an industry, rising
to 99.7% in 2026. The SNI is the advertiser's, not the client's: staffing and recruitment firms (SNI 78) post 29% of
the ads that have an industry. Source: Statistics Sweden (SCB), company register.

## Small samples

When a period has fewer than 30 matching ads the tool still returns the numbers, with a warning: a share from a
handful of ads moves a lot by chance.
