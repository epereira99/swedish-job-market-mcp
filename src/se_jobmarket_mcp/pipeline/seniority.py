"""Seniority, step 4 (rules): student | junior | mid | senior | unknown, from the headline and the ad text.

The rules are the labelling guide's seniority table (evals/labeling_guide.md, revised by Eduardo, DECISIONS C22):
- the title wins over the text;
- junior words about the role give junior, always ("Är du nyutexaminerad eller har jobbat några år" is junior);
- senior or lead about the role gives senior;
- years of experience: under 2 junior (mid if it is management experience), 2-3 mid, 4+ senior; the highest
  requirement in the ad counts
  ("5+ years, and 2+ years of Kafka" is senior), a range by its minimum ("3-5 years" is 3);
- "några / flera års", "a few / several years" -> mid; "gedigen" / "extensive" without a number gives nothing.
"Junior" and "senior" in the text only count about the role ("we are looking for a senior ..."), not colleagues
("mentoring junior staff", "seniora kollegor"). A student signal in the text only counts without any other signal.
Ads the rules leave as `unknown` stay unknown: there is no LLM pass over the corpus (DECISIONS C26).

Run: uv run python -m se_jobmarket_mcp.pipeline.seniority
"""

import re

import duckdb

from se_jobmarket_mcp import config
from se_jobmarket_mcp.pipeline.download import write_parquet

LEVELS = ("student", "junior", "mid", "senior")  # lowest first
COLUMNS = {"source_id": "VARCHAR", "seniority": "VARCHAR", "method": "VARCHAR", "signal": "VARCHAR"}


def _words(*patterns: str) -> re.Pattern:
    return re.compile(r"(?<![\w-])(?:" + "|".join(patterns) + r")(?![\w])", re.IGNORECASE)


STUDENT = _words(
    r"exjobb\w*",
    r"examensarbete\w*",
    r"thesis",
    r"master'?s thesis",
    r"praktik\w*",
    r"internship\w*",
    r"intern",
    r"sommarjobb\w*",
    r"summer jobs?",
    r"studentjobb\w*",
    r"extrajobb\w*",
    r"student\w*",
)
STUDENT_TEXT = _words(  # in the text only what makes the job itself a student job, not "maybe you are studying"
    r"exjobb\w*",
    r"examensarbete\w*",
    r"thesis (?:work|project|worker)s?",
    r"master'?s thesis",
    r"internship\w*",
    r"sommarjobb\w*",
    r"summer jobs?",
    r"studentjobb\w*",
    r"extrajobb för studenter",
)
_JUNIOR = (  # junior wherever they appear; bare "junior" needs the role context below
    r"trainee\w*",
    r"graduate programs?",
    r"ny(?:ut)?exam\w*",  # nyexaminerad, nyutexaminerad, and the common typo "nyexamnierad"
    r"early[- ]career",
    r"early in your career",
    r"(?:i )?början av (?:din )?karriär\w*",
    r"(?:tidigt|tidigare) i (?:din )?karriär\w*",
    r"newly graduated",
    r"new graduates?",
    r"recent(?:ly)? graduated?s?",
    r"entry[- ]level",
    r"första jobb\w*",
    r"direkt från (?:högskola|universitet)\w*",
    r"(?:fresh|straight) (?:out of|from) (?:university|college|school)",
)
JUNIOR = _words(*_JUNIOR)  # in the text: bare "graduate" is mostly "graduate degree"
JUNIOR_TITLE = _words(*_JUNIOR, r"junior\w*", r"graduates?")
# "söker en senior", "looking for a Senior Javascript developer", "du är junior": the word describes the role
_ROLE = (
    r"(?<![\w-])(?:söker|letar efter|looking for|seeking|hiring|as an?|som|du är|är du|you are|you're|tjänst som|"
    r"roll som|position as|role as)\W+(?:[\w/.#+-]+\W+)?"
)
# or an article right before it: "en senior systemkonsult", "a Senior developer" (colleagues: plural, no article)
_ROLE_OR_ARTICLE = rf"(?:{_ROLE}|(?<![\w-])(?:en|ett|a|an)\s+)"
JUNIOR_ROLE = re.compile(_ROLE_OR_ARTICLE + r"(junior\w*)(?![\w])", re.IGNORECASE)
SENIOR_ROLE = re.compile(_ROLE_OR_ARTICLE + r"(senior(?!ity)\w*|lead|principal)(?![\w])", re.IGNORECASE)
SENIOR_TITLE = _words(
    r"senior(?!ity)\w*",
    r"sr\.?",
    r"lead",
    r"leader",
    r"ledare",
    r"principal",
    r"expert\w*",
    r"erfar(?:en|et|na|ne)",  # the adjective; not "erfarenhet" (experience): "Utvecklare med erfarenhet av C++"
    r"experienced",  # the title word "erfaren" in English; in the text neither counts
    r"director",
    r"direktör\w*",
)
FEW_YEARS = _words(
    r"(?<!eller )några års",  # "något eller några års" is a range from one year: ABOUT_A_YEAR
    r"(?<!eller )några år",
    r"flera års",
    r"flera år",
    r"flerårig\w*",  # "flerårig erfarenhet" is "flera års erfarenhet"
    r"a few years",
    r"several years",
    r"some years",
    r"a couple of years",
    r"ett par års?",
)
ABOUT_A_YEAR = _words(r"något(?: eller några)? års?", r"a year or (?:two|so)")  # junior, like "minst 1 år"
SENIOR_EXPERIENCE = _words(r"senior (?:experience|erfarenhet)", r"seniorerfarenhet")
MANAGEMENT = re.compile(r"management|ledning|ledar|leadership|\bchef|manager", re.IGNORECASE)

_NUMBER_WORDS = {
    "ett": 1,
    "en": 1,
    "one": 1,
    "två": 2,
    "two": 2,
    "tre": 3,
    "three": 3,
    "fyra": 4,
    "four": 4,
    "fem": 5,
    "five": 5,
    "sex": 6,
    "six": 6,
    "sju": 7,
    "seven": 7,
    "åtta": 8,
    "eight": 8,
    "nio": 9,
    "nine": 9,
    "tio": 10,
    "ten": 10,
}
_NUM = r"(\d{1,2}|" + "|".join(_NUMBER_WORDS) + r")"
_NUM_TO = r"(?:\d{1,2}|" + "|".join(_NUMBER_WORDS) + r")"  # the range's upper end: "two to five", "2 and 5"
# "minst 3 års erfarenhet", "3-5 years of experience", "5+ years", "at least five years": the number must be tied to
# experience by a word after it or "minst / at least" before it ("founded 5 years ago" is not a requirement)
YEARS = re.compile(
    rf"(?<![\w-])(?P<pre>minst|at least|(?:a )?minimum(?: of)?|min\.?|more than|mer än|över)?\s*{_NUM}"
    rf"\s*(?:(?:-|–|till|to|up to|and|och)\s*{_NUM_TO})?\s*(?P<more>or more|eller mer)?\s*"
    r"(?P<plus>\+)?\s*(?:års?|years?'?|yrs?)(?![\w])(?=(?P<post>.{0,60}))",  # lookahead: a next mention may sit in it
    re.IGNORECASE,
)
_EXPERIENCE = re.compile(  # after the number: "års erfarenhet", "years as a developer", "years applied knowledge"
    r"erfaren|experience|arbetslivs|yrkes|knowledge|kunskap|\bas an?\b|\bsom\b|working|arbete", re.IGNORECASE
)
_EXPERIENCE_BEFORE = re.compile(
    r"erfaren|experience|arbetat|jobbat|worked|working", re.IGNORECASE
)  # "arbetat ... i 3 år"


YEARS_FIELD = re.compile(r"years of experience:\s*(\d{1,2})(?!\d)", re.IGNORECASE)  # "Min years of experience: 5"
MAX_YEARS = 12  # larger numbers are the company's history ("15 års erfarenhet av bemanningsbranschen")


def _years_level(years: int, management: bool = False) -> str:
    """Under 2 years is junior, unless it is management experience ("1 år av testledning"); 2-3 mid; 4+ senior."""
    if years < 2:
        return "mid" if management else "junior"
    return "mid" if years <= 3 else "senior"


def experience_requirements(text: str) -> list[tuple[int, str, bool]]:
    """Every years-of-experience requirement: (years, a range by its minimum; the words; is it management?)."""
    found = []
    for m in YEARS.finditer(text):
        before = text[max(0, m.start() - 40) : m.start()]
        if m["pre"] or m["plus"] or m["more"] or _EXPERIENCE.search(m["post"]) or _EXPERIENCE_BEFORE.search(before):
            value = m[2].lower()
            years = int(value) if value.isdigit() else _NUMBER_WORDS[value]
            if years <= MAX_YEARS:
                found.append((years, m[0].strip()[:60], bool(MANAGEMENT.search(m["post"]))))
    for m in YEARS_FIELD.finditer(text):
        if int(m[1]) <= MAX_YEARS:
            found.append((int(m[1]), m[0].strip(), False))
    return found


def required_years(text: str) -> tuple[int, str] | None:
    """The highest number of years of experience the text asks for, and the words."""
    found = experience_requirements(text)
    return max(found)[:2] if found else None


def seniority(headline: str, text: str) -> tuple[str, str]:
    """(label, the words that decided it); ("unknown", "") when no rule applies."""
    headline, text = headline or "", text or ""
    if m := STUDENT.search(headline):
        return "student", m[0]
    if m := JUNIOR_TITLE.search(headline):  # junior before senior: "Junior/Senior utvecklare" accepts juniors
        return "junior", m[0]
    if m := SENIOR_TITLE.search(headline):
        return "senior", m[0]
    if m := JUNIOR.search(text) or JUNIOR_ROLE.search(text):
        return "junior", m[0]
    if m := SENIOR_ROLE.search(text) or SENIOR_EXPERIENCE.search(text):
        return "senior", m[0]
    experience = [(_years_level(y, mgmt), words) for y, words, mgmt in experience_requirements(text)]
    if m := ABOUT_A_YEAR.search(text):
        experience.append(("junior", m[0]))
    if m := FEW_YEARS.search(text):
        experience.append(("mid", m[0]))
    if experience:
        return max(experience, key=lambda s: LEVELS.index(s[0]))  # the highest requirement counts
    if m := STUDENT_TEXT.search(text):
        return "student", m[0]
    return "unknown", ""


def main() -> None:
    con = duckdb.connect()
    ads = con.execute(f"select source_id, headline, description from read_parquet('{config.ADS_PARQUET}')")

    def rows():
        while batch := ads.fetchmany(10_000):
            for source_id, headline, text in batch:
                label, signal = seniority(headline, text)
                yield {"source_id": source_id, "seniority": label, "method": "rules", "signal": signal}

    write_parquet(rows(), config.SENIORITY_PARQUET, COLUMNS)
    duckdb.sql(f"""select seniority, count(*) ads, round(100 * count(*) / sum(count(*)) over (), 1) pct
                   from '{config.SENIORITY_PARQUET}' group by 1 order by 2 desc""").show()


if __name__ == "__main__":
    main()
