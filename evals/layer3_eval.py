"""Layer 3 model choice (Checkpoint 3): a candidate LLM on the eval ads layers 1-2 leave thin, scored against the C20
(skills) and C25 (seniority) targets for several thresholds N, with the cost of a full run.

Layer 3 uses the labeler's prompt: skills with a quote (checked by code) and a canonical name, plus seniority. Code
keeps only skills that map to a dictionary skill; the rest are the `unknown_terms` for dictionary review. One run on
the ads with fewer than max(N) skills scores every N, because a smaller N uses a subset of the same answers.

Run: uv run python evals/layer3_eval.py <model>
"""

import sys
from collections import Counter

import duckdb
import yaml
from extraction_eval import ADJUDICATED, EVAL_SAMPLE, LABELS, gold, predictions, score, with_adjudication
from labeler import blind_ads, label, machine_skills, sample_ads
from seniority_eval import SETS, reference, texts

from se_jobmarket_mcp import config
from se_jobmarket_mcp.pipeline.extract_skills import Matcher, load_dictionary
from se_jobmarket_mcp.pipeline.seniority import seniority

THRESHOLDS = (2, 3, 5)  # layer 3 runs on ads where layers 1-2 find fewer than N skills


def corpus_residuals() -> dict[int, int]:
    """Ads in the whole corpus with fewer than N layer 1-2 skills, per N."""
    files = ", ".join(f"'{config.SKILLS_DIR}/layer{n}.parquet'" for n in (1, 2))
    counts = duckdb.sql(f"""
        select coalesce(k, 0) k, count(*) ads from read_parquet('{config.ADS_PARQUET}') a
        left join (select source_id, count(distinct skill_id) k from read_parquet([{files}]) group by 1) s
        using (source_id) group by 1""").fetchall()
    return {n: sum(ads for k, ads in counts if k < n) for n in THRESHOLDS}


def combined(base: dict[str, set], llm: dict[str, dict], n: int, matcher: Matcher) -> dict[str, set]:
    """Layers 1-2, plus layer 3's dictionary skills on the ads with fewer than n layer 1-2 skills."""
    out = {}
    for a, found in base.items():
        items = llm.get(a, {"skills": []})["skills"] if len(found) < n else []  # an ad layer 3 failed on adds nothing
        out[a] = found.union(*(machine_skills(i, matcher) for i in items))
    return out


def main() -> None:
    model, matcher = sys.argv[1], Matcher(load_dictionary()["skills"])
    ref_labels = yaml.safe_load(SETS["eval_old"].read_text())  # DeepSeek's skill labels on the 1,012 eval ads
    skills, outside = gold(ref_labels, matcher)
    base = predictions(list(skills), (1, 2))
    thin = {a for a in base if len(base[a]) < max(THRESHOLDS)}
    eval_llm, eval_stats = label(model, [ad for ad in sample_ads("eval") if ad[0] in thin])

    human = [a for a in yaml.safe_load(LABELS.read_text()) if a["split"] == "test"]
    pool_skills, pool_outside = gold(with_adjudication(human, yaml.safe_load(ADJUDICATED.read_text())), matcher)
    test_llm, test_stats = label(model, blind_ads("test"))
    pool_base = predictions(list(pool_skills), (1, 2))

    per_ad = (eval_stats["cost_usd"] + test_stats["cost_usd"]) / (len(eval_llm) + len(test_llm))
    errors = eval_stats["errors"] + test_stats["errors"]
    print(f"## {model}: {len(eval_llm)} eval + {len(test_llm)} test ads, ${per_ad:.5f}/ad, {len(errors)} errors")
    kept, dropped = eval_stats["skills_kept"], eval_stats["skills_dropped"]
    print(f"quote check dropped {dropped} of {kept + dropped} skills")
    unknown_terms = Counter(
        i["canonical"] for lab in eval_llm.values() for i in lab["skills"] if not machine_skills(i, matcher)
    )
    print(f"unknown_terms: {sum(unknown_terms.values())}, most common {unknown_terms.most_common(8)}")

    years = dict(duckdb.sql(f"select source_id, y::varchar from '{EVAL_SAMPLE}'").fetchall())
    sen_ref, sen_texts = reference("eval"), texts(list(skills))
    rules = {a: seniority(*sen_texts[a])[0] for a in skills}
    test_texts = texts([a["source_id"] for a in human])
    test_rules = {a["source_id"]: seniority(*test_texts[a["source_id"]])[0] for a in human}
    human_sen = {a["source_id"]: a["seniority"] for a in human}
    full = corpus_residuals()
    head = f"{'N':>2} {'P':>6} {'R':>6} {'R_all*':>6} {'min year':>13} {'pool P':>6} {'sen acc':>7} {'unknown':>7}"
    print(head + f" {'test unk->lbl':>13} {'ads (full run)':>14} {'cost':>7}")
    for n in THRESHOLDS:
        pred = combined(base, eval_llm, n, matcher)
        s = score(pred, skills, outside)
        by_year = {
            y: score(*({a: d[a] for a in skills if years[a] == y} for d in (pred, skills, outside)))
            for y in sorted(set(years.values()))
        }
        worst = min(by_year, key=lambda y: by_year[y]["recall_all_corrected"])
        pool = score(combined(pool_base, test_llm, n, matcher), pool_skills, pool_outside)
        layer3 = {a for a in skills if rules[a] == "unknown" and len(base[a]) < n and a in eval_llm}
        sen = {a: eval_llm[a]["seniority"] if a in layer3 else rules[a] for a in skills}  # never overrides the rules
        acc = sum(sen[a] == sen_ref[a] for a in skills) / len(skills)
        unk = sum(sen[a] == "unknown" for a in skills) / len(skills)
        # C25 (2): human-unknown test ads that layer 3 gives a label (it only sees the rules-unknown ones)
        overlabelled = sum(
            human_sen[a] == "unknown"
            and test_rules[a] == "unknown"
            and len(pool_base[a]) < n
            and test_llm.get(a, {}).get("seniority", "unknown") != "unknown"
            for a in human_sen
        )
        print(
            f"{n:>2} {s['precision']:>6.1%} {s['recall']:>6.1%} {s['recall_all_corrected']:>6.1%} "
            f"{worst} {by_year[worst]['recall_all_corrected']:>6.1%} {pool['precision']:>6.1%} {acc:>7.1%} "
            f"{unk:>7.1%} {overlabelled:>13} {full[n]:>14,} ${full[n] * per_ad:>6.0f}"
        )
    print("targets: P >= 80%, R_all* >= 80% (every year >= 75%), pool P >= 85%, seniority acc >= 88%, unknown <= 40%,")
    print(f"test unk->lbl <= 1 (of {sum(v == 'unknown' for v in human_sen.values())} human-unknown test ads)")


if __name__ == "__main__":
    main()
