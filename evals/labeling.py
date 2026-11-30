"""Blind labelling set: sample ads, write one Markdown file per ad to fill in, read the labels back.

Ad text is written to data/labeling/ (git-ignored: ads can name contact people); only labels, keyed by source_id, are
committed to evals/labels/.

Run: uv run python evals/labeling.py sample   |   uv run python evals/labeling.py collect
"""

import sys
from pathlib import Path

import duckdb

BLIND_DIR = Path("data/labeling/blind")
LABELS = Path("evals/labels/human_blind.yaml")
N, DEV = 50, 10  # DEV ads may be used to tune the labeler; the other 40 are held out (DECISIONS C5)
SENIORITY = {"student", "junior", "mid", "senior", "unknown"}  # student added 2026-11-18 (DECISIONS C9)
LANGUAGE_FIELDS = (
    "languages_required: unknown  # unknown if the ad says nothing about languages, else a list: [swedish]\n"
    "languages_merit: unknown  # spoken languages that are a plus; [] if none\n"
)


def sample(con: duckdb.DuckDBPyConnection, n: int = N) -> list[tuple]:
    """n ads spread evenly over the years, in a fixed random order (hash), so the first DEV are random too."""
    return con.sql(f"""
        select source_id, y, language, headline, description from (
            select *, year(published_at) y,
                   row_number() over (partition by year(published_at) order by hash(source_id || 'blind')) rank
            from read_parquet('data/ads.parquet'))
        order by rank, hash(y) limit {n}""").fetchall()


def ad_file(i: int, source_id: str, year: int, language: str, headline: str, text: str) -> str:
    split = "dev" if i < DEV else "test"
    return (
        f"---\nsource_id: '{source_id}'\nsplit: {split}\n"
        "seniority:  # student | junior | mid | senior | unknown\n"
        f"{LANGUAGE_FIELDS}skills:\n  -\n---\n\n"
        f"# {headline}\n\n*{year}, {language}*\n\n{text}\n"
    )


def _languages(front: dict, key: str) -> str | list[str]:
    value = front.get(key)
    if value == "unknown":
        return value
    if not isinstance(value, list):
        raise ValueError(f"{front['source_id']}: {key} must be unknown or a list like [swedish]")
    return [str(x).strip().lower() for x in value]


def parse(md: str) -> dict:
    import yaml  # pending approval as a dependency; only needed to read labels back

    front = yaml.safe_load(md.split("---")[1])
    skills = [s.strip() for s in front.get("skills") or [] if s and str(s).strip()]
    languages = {k: _languages(front, k) for k in ("languages_required", "languages_merit")}
    if (languages["languages_required"] == "unknown") != (languages["languages_merit"] == "unknown"):
        raise ValueError(f"{front['source_id']}: languages are both unknown (ad says nothing) or both lists")
    if front.get("seniority") not in SENIORITY:
        raise ValueError(f"{front['source_id']}: seniority must be one of {sorted(SENIORITY)}")
    return {
        "source_id": str(front["source_id"]),
        "split": front["split"],
        "seniority": front["seniority"],
        "languages_required": languages["languages_required"],
        "languages_merit": languages["languages_merit"],
        "skills": skills,
    }


def main() -> None:
    if sys.argv[1] == "sample":
        BLIND_DIR.mkdir(parents=True, exist_ok=True)
        for i, row in enumerate(sample(duckdb.connect())):
            (BLIND_DIR / f"{i + 1:02}.md").write_text(ad_file(i, *row))
        print(f"wrote {N} ads to {BLIND_DIR}")
    else:
        labels = [parse(p.read_text()) for p in sorted(BLIND_DIR.glob("*.md"))]
        LABELS.parent.mkdir(parents=True, exist_ok=True)
        import yaml

        LABELS.write_text(yaml.safe_dump(labels, allow_unicode=True, sort_keys=False))
        print(f"{len(labels)} labelled ads -> {LABELS}")


if __name__ == "__main__":
    main()
