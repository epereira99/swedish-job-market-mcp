"""Seniority eval (CLAUDE.md §5.3, item 2): the rules against labelled ads.

Three sets, each scored against its own reference:
- dev: the 2,002 second-round discovery ads, DeepSeek labels under the current guide. The rules are tuned on these only.
- eval: the 1,012 eval ads, DeepSeek labels (labeler seniority accuracy vs the human: 87.5% on the 40 test ads).
- test: the 40 human-labelled test ads.
Reports accuracy, the share each side leaves `unknown`, the rules' accuracy on the ads they do label (only the
unknown ones go to the LLM), and a confusion matrix.

Judging (DECISIONS C21): `disagreements` writes 50 random eval ads where the rules and DeepSeek disagree, the two
proposals shown in random order without their source; the human writes the right label; `judged` scores both.

Run: uv run python evals/seniority_eval.py [dev|eval|test] [--errors N]
     uv run python evals/seniority_eval.py disagreements | judge | judged
"""

import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

import duckdb
import yaml

from se_jobmarket_mcp import config
from se_jobmarket_mcp.pipeline.seniority import LEVELS, seniority

SETS = {
    "dev": Path("evals/labels/machine_discovery2_deepseek__deepseek-v4.1-flash.yaml"),  # current guide (C26)
    "eval": Path("evals/labels/seniority_eval_deepseek__deepseek-v4.1-flash.yaml"),  # relabelled under C22 (`relabel`)
    "test": Path("evals/labels/human_blind.yaml"),
    "eval_old": Path("evals/labels/machine_eval_deepseek__deepseek-v4.1-flash.yaml"),  # pre-C22 rules: the judging
}
LABELS = (*LEVELS, "unknown")
JUDGE_DIR = Path("data/labeling/seniority")  # git-ignored: the ads to read, the review file and the answer key
JUDGING, KEY = JUDGE_DIR / "judging.yaml", JUDGE_DIR / "key.json"
JUDGED = Path("evals/labels/seniority_judged.yaml")  # the human's answers, no ad text
N_JUDGE = 50


def reference(name: str) -> dict[str, str]:
    rows = yaml.safe_load(SETS[name].read_text())
    return {str(r["source_id"]): r["seniority"] for r in rows if name != "test" or r["split"] == "test"}


def texts(source_ids: list[str]) -> dict[str, tuple[str, str]]:
    rows = duckdb.execute(
        f"select source_id, headline, description from read_parquet('{config.ADS_PARQUET}') "
        "where list_contains(?, source_id)",
        [source_ids],
    ).fetchall()
    return {sid: (h, d) for sid, h, d in rows}


def score(pred: dict[str, str], ref: dict[str, str]) -> dict:
    ids = list(ref)
    labelled = [a for a in ids if pred[a] != "unknown"]
    return {
        "ads": len(ids),
        "accuracy": sum(pred[a] == ref[a] for a in ids) / len(ids),
        "unknown_rules": sum(pred[a] == "unknown" for a in ids) / len(ids),
        "unknown_reference": sum(ref[a] == "unknown" for a in ids) / len(ids),
        "accuracy_when_labelled": sum(pred[a] == ref[a] for a in labelled) / len(labelled) if labelled else 0.0,
        "confusion": Counter((ref[a], pred[a]) for a in ids),
    }


def _order(source_id: str) -> str:
    return hashlib.sha256(f"{source_id}seniority".encode()).hexdigest()  # fixed random order


def write_disagreements() -> None:
    from labeler import CACHE_DIR, PROMPT_VERSION  # DeepSeek's cached answers hold its seniority_quote

    ref = reference("eval_old")
    ads = texts(list(ref))
    rules = {a: seniority(*ads[a]) for a in ref if a in ads}
    picked = sorted((a for a in rules if rules[a][0] != ref[a]), key=_order)[:N_JUDGE]
    JUDGE_DIR.mkdir(parents=True, exist_ok=True)
    cache = CACHE_DIR / "deepseek__deepseek-v4.1-flash" / PROMPT_VERSION
    items, key = [], {}
    flips = [i % 2 for i in range(len(picked))]  # exactly half the ads show the rules' label first
    random.Random(0).shuffle(flips)
    for i, a in enumerate(picked, 1):
        quote = json.loads((cache / f"{a}.json").read_text())["output"]["seniority_quote"]
        options = [("rules", rules[a][0], rules[a][1]), ("deepseek", ref[a], quote)]
        if flips[i - 1]:
            options.reverse()
        key[a] = [o[0] for o in options]
        (JUDGE_DIR / f"{i:02}.md").write_text(f"# {ads[a][0]}\n\n{ads[a][1]}\n")
        items.append(
            {"ad": f"{i:02}.md", "source_id": a}
            | {f"option_{n}": {"label": o[1], "because": o[2] or "(no signal)"} for n, o in enumerate(options, 1)}
            | {"answer": None}
        )
    header = "# For each ad set answer: student | junior | mid | senior | unknown, per the guide's seniority table.\n"
    JUDGING.write_text(header + yaml.safe_dump(items, allow_unicode=True, sort_keys=False, width=120))
    KEY.write_text(json.dumps(key))
    print(f"{len(items)} of {sum(rules[a][0] != ref[a] for a in rules)} disagreements -> {JUDGING}")


JUDGE_MODEL = "anthropic/claude-sonnet-5.5"  # neither the rules nor DeepSeek (DECISIONS C22, option 1)
BEFORE_C22 = JUDGE_DIR / "judging.before-c22.yaml"  # answers given before the rules were revised on them
N_SPOT = 10


def judge() -> None:
    """The independent model labels all 50 ads blind (guide's seniority section + the ad, no options); prints the
    unanswered ads the human spot-checks."""
    from labeler import SENIORITY_SCHEMA, SENIORITY_SYSTEM, _seniority_only, label

    items = yaml.safe_load(JUDGING.read_text())
    ads = texts([i["source_id"] for i in items])
    pairs = [(a, f"{h}\n\n{d}") for a, (h, d) in ads.items()]
    out, stats = label(JUDGE_MODEL, pairs, SENIORITY_SYSTEM, SENIORITY_SCHEMA, _seniority_only, reasoning=True)
    (JUDGE_DIR / "judge.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"{JUDGE_MODEL}: {len(out)} ads, cost ${stats['cost_usd']:.3f}, errors {stats['errors']}")
    open_items = sorted((i for i in items if i["answer"] is None), key=lambda i: _order(i["source_id"]))
    print("spot-check these (fill `answer`):", ", ".join(sorted(i["ad"] for i in open_items[:N_SPOT])))


def score_judged() -> None:
    """Rules (as they are now) and DeepSeek against the truth: the human's answer where given, else the judge's."""
    items, judged = yaml.safe_load(JUDGING.read_text()), json.loads((JUDGE_DIR / "judge.json").read_text())
    before = {i["ad"] for i in yaml.safe_load(BEFORE_C22.read_text()) if i["answer"] is not None}
    ads, ref = texts([i["source_id"] for i in items]), reference("eval_old")
    human = {i["source_id"]: i["answer"] for i in items if i["answer"] is not None}
    if bad := [a for a, v in human.items() if v not in LABELS]:
        raise ValueError(f"answers must be one of {LABELS}: {bad}")
    agree = [a for a in human if judged[a]["seniority"] == human[a]]
    print(f"judge vs human on the {len(human)} ads both labelled: {len(agree)} agree ({len(agree) / len(human):.0%})")
    truth = {i["source_id"]: human.get(i["source_id"], judged[i["source_id"]]["seniority"]) for i in items}
    JUDGED.write_text(
        yaml.safe_dump(
            [{"source_id": a, "seniority": v, "by": "human" if a in human else JUDGE_MODEL} for a, v in truth.items()],
            sort_keys=False,
        )
    )
    for name, group in (
        ("judged before the rule change (not a clean test)", [i for i in items if i["ad"] in before]),
        ("judged after it (clean)", [i for i in items if i["ad"] not in before]),
    ):
        ids = [i["source_id"] for i in group]
        rules = sum(seniority(*ads[a])[0] == truth[a] for a in ids)
        deep = sum(ref[a] == truth[a] for a in ids)
        print(
            f"{name}: {len(ids)} ads | rules right {rules} ({rules / len(ids):.0%}) | "
            f"DeepSeek (old rules) right {deep} ({deep / len(ids):.0%})"
        )


def relabel() -> None:
    """DeepSeek's seniority on the eval ads under the current guide, seniority-only so the skill labels stay as they
    are (DECISIONS C22)."""
    from labeler import SENIORITY_SCHEMA, SENIORITY_SYSTEM, _seniority_only, label, sample_ads

    out, stats = label(
        "deepseek/deepseek-v4.1-flash", sample_ads("eval"), SENIORITY_SYSTEM, SENIORITY_SCHEMA, _seniority_only
    )
    SETS["eval"].write_text(yaml.safe_dump([{"source_id": a, "seniority": v["seniority"]} for a, v in out.items()]))
    print(f"{len(out)} ads, ${stats['cost_usd']:.3f}, errors {len(stats['errors'])} -> {SETS['eval']}")


def main() -> None:
    if sys.argv[1:2] == ["relabel"]:
        return relabel()
    if sys.argv[1:2] == ["disagreements"]:
        return write_disagreements()
    if sys.argv[1:2] == ["judged"]:
        return score_judged()
    if sys.argv[1:2] == ["judge"]:
        return judge()
    name = sys.argv[1] if len(sys.argv) > 1 else "dev"
    ref = reference(name)
    ads = texts(list(ref))
    ref = {a: v for a, v in ref.items() if a in ads}
    decided = {a: seniority(*ads[a]) for a in ref}
    s = score({a: d[0] for a, d in decided.items()}, ref)
    print(f"## {name}: {s['ads']} ads")
    print(f"accuracy {s['accuracy']:.1%} | accuracy on ads the rules label {s['accuracy_when_labelled']:.1%}")
    print(f"unknown: rules {s['unknown_rules']:.1%}, reference {s['unknown_reference']:.1%}")
    print("reference \\ rules " + " ".join(f"{x:>8}" for x in LABELS))
    for r in LABELS:
        print(f"{r:<17} " + " ".join(f"{s['confusion'][(r, p)]:>8}" for p in LABELS))
    if "--errors" in sys.argv and name == "dev":  # error examples for tuning: dev only, never eval or test
        n = int(sys.argv[sys.argv.index("--errors") + 1])
        for a in [a for a in ref if decided[a][0] != ref[a]][:n]:
            print(f"- ref={ref[a]:<8} rules={decided[a][0]:<8} signal={decided[a][1]!r:<40} title={ads[a][0][:70]!r}")


if __name__ == "__main__":
    main()
