"""Step 3, layers 1-2: skills from JobTech's own tags (layer 1) and from the skills.yaml dictionary (layer 2).

Writes one Parquet per layer to data/ad_skills/, one row per (ad, skill), with the tag label or the matched text so
every hit can be traced back to the ad. The matching rules are documented at the top of skills.yaml.

Run: uv run python -m se_jobmarket_mcp.pipeline.extract_skills
"""

import re
from pathlib import Path

import duckdb
import yaml

from se_jobmarket_mcp import config
from se_jobmarket_mcp.pipeline.download import write_parquet

COLUMNS = {"source_id": "VARCHAR", "skill_id": "VARCHAR", "term": "VARCHAR", "confidence": "DOUBLE"}

# Swedish endings and compound heads allowed right after a case-insensitive term ("Pythonutvecklare", "Azuremiljön",
# "maskininlärningsmodeller"). A closed list, so "Java" never matches "Javascript" and "Scala" never "Scalable".
_ENDING = "s|n|en|et|er|erna|ar|arna|or|orna|ens|ets"
_HEAD = (
    "utvecklare|utveckling|programmerare|programmering|miljö|kunskap|erfarenhet|kod|projekt|plattform|ramverk|"
    "baserad|baserade|baserat|expert|specialist|konsult|tekniker|arkitekt|ingenjör|team|lösning|stack|system|modell|"
    "certifiering|certifierad|kompetens|server|servrar|tjänst|teknik|kurs|utbildning|licens|administratör|"
    "administration|förvaltning|integration|migrering|analys|analytiker"
)


def load_dictionary(path: Path = config.SKILLS_YAML) -> dict:
    return yaml.safe_load(path.read_text())


def terms(skills: list[dict]) -> tuple[dict[str, str], dict[str, str]]:
    """(lowercased term -> skill_id, exact-case term -> skill_id); a term listed as exact is only matched exactly."""
    loose, exact = {}, {}
    for skill in skills:
        for term in skill.get("exact", []):
            exact[term] = skill["id"]
        for term in [skill["name"], *skill.get("aliases", [])]:
            if loose.setdefault(term.lower(), skill["id"]) != skill["id"]:
                raise ValueError(f"skills.yaml: {term!r} is listed under two skills")
    blocked = {term.lower() for term in exact}
    return {t: i for t, i in loose.items() if t not in blocked}, exact


def _alternation(words) -> str:
    """Longest first (JavaScript before Java); no words gives a pattern that never matches, not the empty string."""
    return "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)) or r"(?!)"


class Matcher:
    """Layer 2: dictionary terms on word boundaries; '-' never starts a term, and #/+ never end one (C vs C#/C++)."""

    def __init__(self, skills: list[dict]):
        self.loose, self.exact = terms(skills)
        self._loose = re.compile(
            rf"(?<![\w-])({_alternation(self.loose)})(?:{_ENDING})?(?:{_HEAD})?(?:{_ENDING})?(?![\w#+])"
        )
        # exact terms also stop before '-' and '&': "C-körkort" and "R&D" are not C or R
        self._exact = re.compile(rf"(?<![\w-])({_alternation(self.exact)})(?![\w#+&-])")

    def find(self, text: str) -> dict[str, str]:
        """skill_id -> the first text that matched it."""
        hits = {}
        for m in self._exact.finditer(text):
            hits.setdefault(self.exact[m[1]], m[0])
        for m in self._loose.finditer(text.lower()):
            hits.setdefault(self.loose[m[1]], m[0])
        return hits


def layer1(con: duckdb.DuckDBPyConnection, skills: list[dict]) -> None:
    """JobTech tags whose label is a dictionary name or alias; confidence is JobTech's own prediction score."""
    loose, _ = terms(skills)
    con.sql("create or replace temp table lookup (term varchar, skill_id varchar)")
    con.executemany("insert into lookup values (?, ?)", list(loose.items()))
    con.sql(f"""copy (
        select t.source_id, l.skill_id, any_value(c.label) term, max(c.prediction) confidence
        from read_parquet('{config.TAGS_DIR}/*.parquet') t, unnest(t.competencies) u(c), lookup l
        where lower(c.label) = l.term
          and t.source_id in (select source_id from read_parquet('{config.ADS_PARQUET}'))
        group by all
    ) to '{config.SKILLS_DIR}/layer1.parquet' (format parquet, compression zstd)""")


def layer2(con: duckdb.DuckDBPyConnection, skills: list[dict]) -> None:
    """Dictionary matches in headline + text; one core does all ads in ~4 min, so no parallelism."""
    matcher = Matcher(skills)
    ads = con.execute(f"select source_id, headline || chr(10) || description from read_parquet('{config.ADS_PARQUET}')")

    def rows():
        while batch := ads.fetchmany(10_000):
            for source_id, text in batch:
                for skill_id, term in matcher.find(text).items():
                    yield {"source_id": source_id, "skill_id": skill_id, "term": term, "confidence": 1.0}

    write_parquet(rows(), config.SKILLS_DIR / "layer2.parquet", COLUMNS)


def main() -> None:
    skills = load_dictionary()["skills"]
    config.SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    layer1(con, skills)
    layer2(duckdb.connect(), skills)  # own connection: its cursor streams while layer 2 rows are written
    for layer in (1, 2):
        con.sql(f"""select {layer} layer, count(*) hits, count(distinct source_id) ads, count(distinct skill_id) skills
                    from read_parquet('{config.SKILLS_DIR}/layer{layer}.parquet')""").show()


if __name__ == "__main__":
    main()
