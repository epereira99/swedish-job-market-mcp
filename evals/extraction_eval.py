"""Skill extraction eval against labelled ads: precision/recall per layer combination.

Labels are free text ("Pythonutvecklare", "nätverk"); each one is mapped to dictionary skills with the same matcher as
layer 2. Labels that map to nothing are outside the dictionary: no layer 1-2 system can find them, so they are counted
separately (recall_all includes them, recall only counts what the dictionary covers).

Out-of-dictionary labels are listed for the dev split only, so the dictionary is never grown from test ads.

With machine labels (DeepSeek on the ~1,000 eval ads, C5/C17), results are also broken down by language and year, and
R_all is reported corrected: about half of the labeler's out-of-dictionary labels are not skills (P_OUTSIDE).

Run: uv run python evals/extraction_eval.py [labels.yaml]
     uv run python evals/extraction_eval.py machine evals/labels/machine_eval_<model>.yaml
"""

import sys
from collections import Counter
from pathlib import Path

import duckdb
import yaml

from se_jobmarket_mcp import config
from se_jobmarket_mcp.pipeline.extract_skills import Matcher, load_dictionary

LABELS = Path("evals/labels/human_blind.yaml")
ADJUDICATED = Path("evals/labels/adjudicated.yaml")  # decisions that turn the test labels into the judged pool (C16)
SYSTEMS = {"tags (layer 1)": (1,), "dictionary (layer 2)": (2,), "tags + dictionary": (1, 2)}
EVAL_SAMPLE = Path("data/labeling/machine_sample.parquet")  # year and language of each eval ad
P_OUTSIDE = 0.50  # labeler precision on out-of-dictionary labels, final judged pool (results.md, C17)


def label_skills(label: str, matcher: Matcher) -> set[str]:
    """Dictionary skills a free-text label names; exact-case entries match any casing ("IOS" still means iOS)."""
    found = set(matcher.find(label))
    exact = {term.lower(): skill for term, skill in matcher.exact.items()}
    return found or ({exact[label.lower()]} if label.lower() in exact else set())


def with_adjudication(human: list[dict], decisions: list[dict]) -> list[dict]:
    """The judged pool: human labels the human kept, plus the model-found skills the human accepted."""
    by_ad = {d["source_id"]: d for d in decisions}
    out = []
    for a in human:
        d = by_ad.get(a["source_id"], {})
        kept = [s for s in a["skills"] if s not in set(d.get("human_rejected", []))]
        out.append(a | {"skills": kept + d.get("accepted", [])})
    return out


def _ids(label: str | dict, matcher: Matcher) -> set[str]:
    """A human label is text; a machine label is {skill, canonical}, mapped through either ("vision" via its
    canonical name "computer vision")."""
    if isinstance(label, dict):
        return label_skills(label["skill"], matcher) | label_skills(label["canonical"], matcher)
    return label_skills(label, matcher)


def gold(labels: list[dict], matcher: Matcher) -> tuple[dict[str, set], dict[str, list]]:
    """Per ad: the dictionary skills the labels map to, and the labels that map to none."""
    skills, outside = {}, {}
    for ad in labels:
        mapped = [(label, _ids(label, matcher)) for label in ad["skills"]]
        skills[ad["source_id"]] = set().union(*(ids for _, ids in mapped))
        outside[ad["source_id"]] = [label for label, ids in mapped if not ids]
    return skills, outside


def predictions(source_ids: list[str], layers: tuple[int, ...]) -> dict[str, set]:
    files = ", ".join(f"'{config.SKILLS_DIR}/layer{n}.parquet'" for n in layers)
    rows = duckdb.execute(
        f"select source_id, skill_id from read_parquet([{files}]) where list_contains(?, source_id)", [source_ids]
    ).fetchall()
    found = {sid: set() for sid in source_ids}
    for sid, skill in rows:
        found[sid].add(skill)
    return found


def score(pred: dict[str, set], skills: dict[str, set], outside: dict[str, list]) -> dict:
    tp = sum(len(pred[a] & skills[a]) for a in skills)
    n_pred = sum(len(pred[a]) for a in skills)
    n_gold = sum(len(s) for s in skills.values())
    n_outside = sum(len(o) for o in outside.values())
    return {
        "precision": tp / n_pred if n_pred else 0.0,
        "recall": tp / n_gold if n_gold else 0.0,
        "recall_all": tp / (n_gold + n_outside) if n_gold + n_outside else 0.0,
        "recall_all_corrected": tp / (n_gold + P_OUTSIDE * n_outside) if n_gold + n_outside else 0.0,
        "predicted": n_pred,
        "gold": n_gold,
        "outside": n_outside,
    }


def machine_report(labels: list[dict], matcher: Matcher) -> None:
    """Baseline on machine labels: every system overall and per language, tags vs tags + dictionary per year."""
    meta = {
        sid: (str(y), lang)
        for sid, y, lang in duckdb.sql(f"select source_id, y, language from '{EVAL_SAMPLE}'").fetchall()
    }
    skills, outside = gold(labels, matcher)
    preds = {name: predictions(list(skills), layers) for name, layers in SYSTEMS.items()}
    groups = [("all", set(skills))]
    groups += [(lang, {a for a in skills if meta[a][1] == lang}) for lang in ("sv", "en")]
    groups += [(y, {a for a in skills if meta[a][0] == y}) for y in sorted({m[0] for m in meta.values()})]
    print(
        f"{'ads':<5} {'n':>5} {'system':<22} {'P':>6} {'R':>6} {'R_all':>6} {'R_all*':>6} "
        f"{'pred':>5} {'gold':>5} {'out':>5}"
    )
    for name, ads in groups:
        for system in SYSTEMS if name in ("all", "sv", "en") else ("tags (layer 1)", "tags + dictionary"):
            sc = score(*({a: d[a] for a in ads} for d in (preds[system], skills, outside)))
            print(
                f"{name:<5} {len(ads):>5} {system:<22} {sc['precision']:>6.1%} {sc['recall']:>6.1%} "
                f"{sc['recall_all']:>6.1%} {sc['recall_all_corrected']:>6.1%} {sc['predicted']:>5} {sc['gold']:>5} "
                f"{sc['outside']:>5}"
            )
    print(f"R_all* = R_all with out-of-dictionary labels weighted by the labeler's precision on them ({P_OUTSIDE:.0%})")


def main() -> None:
    if sys.argv[1:2] == ["machine"]:
        machine_report(yaml.safe_load(Path(sys.argv[2]).read_text()), Matcher(load_dictionary()["skills"]))
        return
    labels = yaml.safe_load((Path(sys.argv[1]) if len(sys.argv) > 1 else LABELS).read_text())
    matcher = Matcher(load_dictionary()["skills"])
    tables = [(s, [a for a in labels if a["split"] == s]) for s in ("test", "dev")]
    if ADJUDICATED.exists():
        pool = with_adjudication(tables[0][1], yaml.safe_load(ADJUDICATED.read_text()))
        tables.insert(0, ("test, judged pool (C16)", pool))
    for split, ads in tables:
        skills, outside = gold(ads, matcher)
        print(f"\n## {split}: {len(ads)} ads")
        print(f"{'system':<22} {'P':>6} {'R':>6} {'R_all':>6} {'pred':>5} {'gold':>5} {'outside':>8}")
        for name, layers in SYSTEMS.items():
            s = score(predictions(list(skills), layers), skills, outside)
            print(
                f"{name:<22} {s['precision']:>6.1%} {s['recall']:>6.1%} {s['recall_all']:>6.1%} "
                f"{s['predicted']:>5} {s['gold']:>5} {s['outside']:>8}"
            )
        if split == "dev":
            print("outside the dictionary (dev only):", Counter(x for o in outside.values() for x in o).most_common())


if __name__ == "__main__":
    main()
