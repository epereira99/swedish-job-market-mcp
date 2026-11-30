# Labelling guide

Used by the human labeller (blind set) and, verbatim, in the automatic labeler's prompt, so both label the same thing.

## Skills

Label every **technical skill** the ad asks for or says the job uses: what a candidate would put in a CV's skills
section.

A skill is a short name (usually 1–3 words), never a task or a sentence ("Testning av komplexa IT-system").

**Label:**
- Programming and query languages (Python, SQL, Java, C#)
- Frameworks and libraries (React, Django, PyTorch, Spring)
- Tools, platforms and products (AWS, Kubernetes, Terraform, dbt, Power BI, SAP, Jira)
- Data formats and protocols (JSON, YAML, REST, TCP/IP)
- Named methods and technical practices (machine learning, CI/CD, Scrum, TDD, DevOps, ITIL, requirements engineering /
  kravanalys, release management, automatiserad testning)
- Technical domains, also broad ones the ad names (cybersecurity, networking / nätverk, databases / databaser,
  monitoring, frontend, backend, web development, embedded systems, data warehousing)
- Certifications, standards, laws and regulations the job asks for (CISA, IREB, ISO 27001, NIST, GDPR, NIS, KSF,
  säkerhetsskyddslagen)
- Project management, when the job itself involves it ("you will act as project manager", projektledning)

Both required ("krav") and nice-to-have ("meriterande") count. The tech stack the team uses counts, even when it isn't
phrased as a requirement.

**Don't label** (check these in order; the first that applies decides):
1. **Not about the job:** technology mentioned only about the company, its customers or its products ("Vår kund
   består av specialister inom SAP", "our customers include Microsoft", "our data platform", "chassis software",
   "live service games"), and internal unit, product or customer names.
2. **A role or job title**, including past ones: Scrum Master, projektledare, "arbetat som Scrum Master eller
   Projektledare". Label the activity only when the job does it (rule above). A title that names a technology or
   domain gives that skill: "Backend-utvecklare inom Java" → backend, Java; "frontend-utvecklare" → frontend;
   "Embedded SW Developers" → embedded software. Colleagues' roles are not the job: "work with backend developers"
   gives nothing.
3. **Education:** degrees, qualifications and what a degree should focus on (BCom, ICWA, "civilingenjör",
   "utbildning med inriktning på systemförvaltning"), years of experience, rankings (Kaggle expert).
4. **Generic activities and words** that fit almost any IT job: utveckling, programmering, systemutveckling,
   mjukvaruutveckling, programvaruutveckling, applikationsutveckling, software development, testning, drift,
   IT-drift, systemdrift, förvaltning, support, administration, automation, IT, IT-tjänster, IT-miljö,
   IT-infrastruktur, IT-system, informationssystem, server / servrar, klient, hårdvara, programvara, operativsystem,
   kontorsprogram, "deployment tools", "trace-verktyg". Name the specific kind instead when the ad gives one
   (enhetstester, automatiserad testning, Wireshark, Jenkins).
5. **Work products and sub-steps of a method:** requirements documents, user stories, epics, acceptance criteria,
   test cases, sprint planning, documents, user accounts, permissions.
6. **Soft skills, traits and business skills:** communicative, driven, "noggrann", sales, procurement, pricing,
   budgeting, vendor relations, change management (organisational), team management, customer care.
7. **Spoken languages** (they go in their own fields, below), driving licence, security clearance, "säkerhetsklassad
   verksamhet".

**Specific and umbrella terms:** label what the ad names, no more. A tool doesn't add its category (Wireshark doesn't
add "network analyzers"). When a heading lists examples, label the examples, each as the ad writes it: "computer
perception (vision, speech and text)" → vision, speech, text.

**Still unsure?** Label it if a recruiter would search CVs for it ("monitoring", "databases": yes; "systemutveckling":
no).

Write each skill **as the ad names it** (`maskininlärning`, `Postgres`); mapping to canonical names happens later.
One entry per skill, even if the ad repeats it.

## Spoken languages

Which spoken languages the ad asks for, in two lists, written in English and lowercase (`swedish`, `english`,
`norwegian`):

- `languages_required`: required ("krav", "du talar och skriver flytande svenska", "fluent English is a must")
- `languages_merit`: a plus, not required ("meriterande", "nice to have", "Swedish is a bonus")

Count a language only when the ad asks for it, not just because the ad is written in it. "Our working language is
English" counts as required.

If the ad says **nothing** about languages, leave both fields as `unknown`. If it mentions any language, fill in
both as lists, using `[]` for an empty one ("Swedish is a plus" → required `[]`, merit `[swedish]`).

## Seniority

Pick one, from the title and the text. Check the rows in this order; the first that applies decides:

| Order | Label | When |
|---|---|---|
| 1 | `student` | The title makes it a job for current students: studentjobb, extrajobb, exjobb / examensarbete / thesis, praktik / internship, sommarjobb |
| 2 | `junior` | The title or the role says junior, trainee, graduate (programme), nyexaminerad / nyutexaminerad, entry level, early career, "i början av din karriär", "första jobbet" |
| 3 | `senior` | The title says senior, lead, leader / ledare, principal, expert, director / direktör, "erfaren"; or the text says the role is senior or lead ("we are looking for a Senior developer", "en senior systemkonsult"), or asks for "senior experience". "Erfaren" / "experienced" in the text is not enough |
| 4 | `junior`, `mid` or `senior` | The ad asks for years of experience: under 2 years is `junior` ("minst 1 år", "något års", "1–2 år"), unless it is management or leadership experience ("1 år av testledning"), which is `mid`; 2–3 years is `mid`; 4+ is `senior`. **The highest requirement counts**: "5+ years, and 2+ years of Kafka" is `senior` (a senior role doesn't need 5 years in every skill). A range counts by its minimum ("3–5 years" is 3). "Några / flera års", "a few / several years" is `mid` |
| 5 | `student` | Only the text makes it a student job (thesis or summer-job offer), with no other signal |
| 6 | `unknown` | None of the above (e.g. only "experience of X" with no amount; "gedigen" / "extensive" without a number) |

"Junior" and "senior" in the text count only when they describe **the role** ("en senior …", "a junior …", "söker
… senior"), not colleagues: "mentoring junior staff", "du får seniora kollegor", "en bra mix av seniora och juniora
utvecklare", "you will work with senior developers" give nothing. "Minst 2 år" is
`mid`. An ad open to "both recent graduates and experienced
people" is `junior` (row 2 comes first). Trainee and graduate programmes are `junior`, not `student`: they hire people
who have finished their studies. A job that only *accepts* students ("maybe you are studying") is not a student job.
Manager titles (chef, manager) are not a seniority signal on their own. Numbers about the company ("15 års erfarenhet
av branschen") are not requirements.
