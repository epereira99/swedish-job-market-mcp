"""Automatic labeler (DECISIONS C5): an LLM labels ads with the same guide as the human labeller.

Every skill comes with the ad's wording, a quote, and a canonical English name (the same for every language and
spelling). Code drops any skill whose quote isn't in the ad or doesn't contain the ad's wording. Responses are cached
per (model, prompt version, ad) in git-ignored data/labeling/machine/, because they quote ad text; labels without
quotes go to evals/labels/.

Run:
  uv run python evals/labeler.py blind <model> [dev|test]      label the human-labelled ads, print agreement
  uv run python evals/labeler.py sample                        draw the eval (~1,000) and discovery (~500) samples
  uv run python evals/labeler.py machine <model> eval|discovery
  uv run python evals/labeler.py candidates <model> [sample]   unmapped skills in discovery labels, for skills.yaml
  uv run python evals/labeler.py adjudicate <model> [<model>...] review list: skills models found that the human lacks
  uv run python evals/labeler.py adjudicated                   collect the human's y/n decisions
"""

import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import yaml
from extraction_eval import label_skills, with_adjudication
from labeling import BLIND_DIR, LABELS

from se_jobmarket_mcp import config
from se_jobmarket_mcp.llm import complete_json
from se_jobmarket_mcp.pipeline.extract_skills import Matcher, load_dictionary

GUIDE = Path("evals/labeling_guide.md").read_text()
CACHE_DIR = Path("data/labeling/machine")
# eval: scored against; discovery: only used to grow skills.yaml, so the dictionary is never tuned on eval ads
SAMPLES = {
    "eval": (Path("data/labeling/machine_sample.parquet"), 46),
    "discovery": (Path("data/labeling/discovery_sample.parquet"), 23),
    "discovery2": (Path("data/labeling/discovery2_sample.parquet"), 91),  # C26: the next dictionary round, ~2,000 ads
}
CANDIDATES = Path("data/labeling/dictionary_candidates.tsv")
ADJUDICATION = Path("data/labeling/adjudication.yaml")  # the human's review list; git-ignored because it quotes ads
ADJUDICATED = Path("evals/labels/adjudicated.yaml")  # the human's decisions, without quotes
WORKERS = 8

SYSTEM = f"""You label job ads to build an evaluation dataset. Follow the labelling guide below exactly; it is the
same guide human labellers use.

For every skill give three things: `skill`, exactly as the ad writes it; `quote`, a short quote (at most 15 words)
copied character for character from one continuous piece of the ad that contains `skill` (for a list item, quote the
item itself, not its heading); and `canonical`, the skill's standard English name,
identical for every language and spelling of the same skill (enhetstester / unit tests -> "unit testing";
VisualStudio -> "Visual Studio"; maskininlärning -> "machine learning"; agilt arbetssätt -> "agile"). Use a product's
official name. One entry per skill: split lists into separate entries ("AWS / Azure or Google Cloud" -> AWS, Azure,
Google Cloud) and never repeat a skill under another wording. Set languages_stated to false when the ad says nothing
about spoken languages; the lists are then ignored. Give the words that decided the seniority label as
seniority_quote ("" for unknown). Precision matters: apply the guide's "Don't label" rules strictly.

<guide>
{GUIDE}
</guide>"""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["skills", "languages_stated", "languages_required", "languages_merit", "seniority", "seniority_quote"],
    "properties": {
        "skills": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["skill", "quote", "canonical"],
                "properties": {
                    "skill": {"type": "string"},
                    "quote": {"type": "string"},
                    "canonical": {"type": "string"},
                },
            },
        },
        "languages_stated": {"type": "boolean"},
        "languages_required": {"type": "array", "items": {"type": "string"}},
        "languages_merit": {"type": "array", "items": {"type": "string"}},
        "seniority": {"type": "string", "enum": ["student", "junior", "mid", "senior", "unknown"]},
        "seniority_quote": {"type": "string"},
    },
}


def _version(system: str, schema: dict) -> str:
    return hashlib.sha256((system + json.dumps(schema)).encode()).hexdigest()[:8]  # cache key: any change re-asks


PROMPT_VERSION = _version(SYSTEM, SCHEMA)

# Seniority alone (DECISIONS C22): relabels seniority after a rule change without re-asking (and so changing) the
# skill labels, and lets a third model judge rules-vs-DeepSeek disagreements blind.
SENIORITY_SYSTEM = f"""You label the seniority of a job ad. Apply the rules below literally, even when the result
feels off. Give the words that decided the label as seniority_quote, copied from the ad ("" for unknown).

<rules>
{GUIDE[GUIDE.index("## Seniority") :]}
</rules>"""
SENIORITY_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["seniority", "seniority_quote"],
    "properties": {
        "seniority": {"type": "string", "enum": ["student", "junior", "mid", "senior", "unknown"]},
        "seniority_quote": {"type": "string"},
    },
}


def _seniority_only(output: dict, _text: str) -> tuple[dict, int]:
    return {"seniority": output["seniority"], "seniority_quote": output["seniority_quote"]}, 0


def _norm(text: str) -> str:
    text = text.translate(str.maketrans("’‘”“", "''\"\""))  # models write straight quotes for the ad's curly ones
    return re.sub(r"\s+", " ", text).strip().lower()


def to_labels(output: dict, ad_text: str) -> tuple[dict, int]:
    """Response -> labels (skills as {skill, canonical, quote}), and how many skills failed the quote check."""
    text, skills, dropped = _norm(ad_text), {}, 0
    for item in output["skills"]:
        skill, quote = item["skill"].strip(), _norm(item["quote"])
        if skill and quote and quote in text and _norm(skill) in quote:
            entry = {"skill": skill, "canonical": item["canonical"].strip() or skill, "quote": item["quote"].strip()}
            skills.setdefault(_norm(entry["canonical"]), entry)  # one entry per canonical skill, whatever the wording
        else:
            dropped += 1
    langs = ("unknown", "unknown")
    if output["languages_stated"]:
        langs = tuple(
            sorted({_norm(x) for x in output[k] if x.strip()}) for k in ("languages_required", "languages_merit")
        )
    labels = {"seniority": output["seniority"], "languages_required": langs[0], "languages_merit": langs[1]}
    return labels | {"skills": list(skills.values())}, dropped


def label(
    model: str,
    ads: list[tuple[str, str]],
    system: str = SYSTEM,
    schema: dict = SCHEMA,
    convert=to_labels,
    reasoning: bool = False,  # some models refuse to run without it (Claude Sonnet 5.5, GPT-6.1 Sol)
) -> tuple[dict[str, dict], dict]:
    """Label (source_id, text) pairs, cached per ad. Returns labels by source_id and run stats (cost, drops, errors).
    Defaults: the full labeler; pass SENIORITY_SYSTEM / SENIORITY_SCHEMA / _seniority_only for seniority alone."""
    cache = CACHE_DIR / model.replace("/", "__") / _version(system, schema)
    cache.mkdir(parents=True, exist_ok=True)

    def one(ad):
        source_id, text = ad
        path = cache / f"{source_id}.json"
        if not path.exists():
            usage = {}
            try:
                output, usage = complete_json(model, system, text, schema, reasoning)
                convert(output, text)  # some providers ignore the schema (Qwen: bare numbers, nulls): never cache those
            except Exception as e:  # one bad response must not stop a 1,000-ad run; it is counted as an error
                return source_id, None, {"error": f"{type(e).__name__}: {e}", "cost": usage.get("cost", 0.0)}
            path.write_text(json.dumps({"output": output, "usage": usage}, ensure_ascii=False))
        cached = json.loads(path.read_text())
        labels, dropped = convert(cached["output"], text)
        return source_id, labels, {"cost": cached["usage"].get("cost", 0.0), "dropped": dropped}

    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(one, ads))
    stats = {
        "ads": len(ads),
        "errors": [s["error"] for _, labels, s in results if labels is None],
        "cost_usd": sum(s.get("cost", 0.0) for _, _, s in results),
        "skills_kept": sum(len(labels.get("skills", [])) for _, labels, _ in results if labels),
        "skills_dropped": sum(s.get("dropped", 0) for _, _, s in results),
    }
    return {sid: labels for sid, labels, _ in results if labels}, stats


def _as_set(languages):
    return languages if languages == "unknown" else frozenset(languages)  # order is not meaningful


def _words(text: str) -> list[str]:
    return re.findall(r"[\w+#]+", text.lower())  # keeps C++ and C# whole


def _contained(short: list[str], long: list[str]) -> bool:
    """Every word of `short` starts a word of `long`; words under 4 letters must be equal (C never matches C++)."""
    return bool(short) and all(any(u == t or (len(t) >= 4 and u.startswith(t)) for u in long) for t in short)


def same_text(a: str, b: str) -> bool:
    """Free-text labels for one skill: equal ignoring spacing and punctuation ("VisualStudio"), or one is an inflected
    or longer form of the other ("riskanalyser", "konsekvensbedömningar (DPIA)")."""
    compact = [re.sub(r"[\s\-.,;:()/]", "", x.lower()) for x in (a, b)]
    return compact[0] == compact[1] or _contained(_words(a), _words(b)) or _contained(_words(b), _words(a))


def machine_skills(item: dict, matcher: Matcher) -> set[str]:
    """Dictionary skills a machine label names, through the ad's wording or the canonical name."""
    return label_skills(item["skill"], matcher) | label_skills(item["canonical"], matcher)


def _agree(m: tuple, h: tuple) -> bool:
    """(machine item, its dictionary skills) vs (human label, its dictionary skills). Labels that both name dictionary
    skills agree only if they name a common one (so "Windows" is not "Windows Server"); otherwise `same_text` decides,
    against the machine label's wording or its canonical name."""
    if m[1] and h[1]:
        return bool(m[1] & h[1])
    return same_text(m[0]["skill"], h[0]) or same_text(m[0]["canonical"], h[0])


def agreement(machine: dict[str, dict], human: list[dict], matcher: Matcher) -> dict:
    """Machine labels scored against human labels (see `_agree`)."""
    m_hit = m_all = h_hit = h_all = seniority = languages = 0
    for ad in human:
        mine = machine[ad["source_id"]]
        h = [(s, label_skills(s, matcher)) for s in ad["skills"]]
        m = [(s, machine_skills(s, matcher)) for s in mine["skills"]]
        m_hit += sum(any(_agree(x, y) for y in h) for x in m)
        h_hit += sum(any(_agree(x, y) for x in m) for y in h)
        m_all, h_all = m_all + len(m), h_all + len(h)
        seniority += mine["seniority"] == ad["seniority"]
        languages += all(_as_set(mine[k]) == _as_set(ad[k]) for k in ("languages_required", "languages_merit"))
    n = len(human)
    return {
        "ads": n,
        "precision": m_hit / m_all if m_all else 0.0,
        "recall": h_hit / h_all if h_all else 0.0,
        "seniority_accuracy": seniority / n if n else 0.0,
        "languages_accuracy": languages / n if n else 0.0,
    }


def _majority(values: list):
    """Most common value; a tie goes to the first model's value (Counter keeps first-seen order)."""
    keys = [json.dumps(v, sort_keys=True) if v == "unknown" else json.dumps(sorted(v)) for v in values]
    return values[keys.index(Counter(keys).most_common(1)[0][0])]


def vote(machines: list[dict[str, dict]], k: int, matcher: Matcher) -> dict[str, dict]:
    """C6 escalation: keep a skill only if at least k models found it (same `_agree` rule as scoring); seniority and
    languages by majority, ties to the first model."""
    out = {}
    for sid in machines[0]:
        clusters = []  # [item, its dictionary skills, models that found it]
        for i, machine in enumerate(machines):
            for item in machine[sid]["skills"]:
                ids = machine_skills(item, matcher)
                match = next((c for c in clusters if _agree((item, ids), (c[0]["canonical"], c[1]))), None)
                if match:
                    match[2].add(i)
                else:
                    clusters.append([item, ids, {i}])
        out[sid] = {
            "seniority": Counter(m[sid]["seniority"] for m in machines).most_common(1)[0][0],
            "languages_required": _majority([m[sid]["languages_required"] for m in machines]),
            "languages_merit": _majority([m[sid]["languages_merit"] for m in machines]),
            "skills": [c[0] for c in clusters if len(c[2]) >= k],
        }
    return out


def candidates(machine: dict[str, dict], matcher: Matcher) -> list[tuple[str, int, Counter]]:
    """Skills no dictionary entry covers, grouped by canonical name: (canonical, ads, wordings seen), most ads first."""
    ads, wordings = defaultdict(set), defaultdict(Counter)
    for source_id, labels in machine.items():
        for item in labels["skills"]:
            if not machine_skills(item, matcher):
                key = _norm(item["canonical"])
                ads[key].add(source_id)
                wordings[key][item["skill"]] += 1
    return sorted(((k, len(ads[k]), wordings[k]) for k in ads), key=lambda c: (-c[1], c[0]))


def _prior(item: dict, ids: set, decided: dict, matcher: Matcher) -> str | None:
    """An earlier decision on the same skill in this ad, by the ad's wording or the skill: "y", "n", or None."""
    if answer := decided.get("written", {}).get(_norm(item["skill"])):
        return answer
    for key, answer in (("accepted", "y"), ("rejected", "n")):
        if any(_agree((item, ids), (name, label_skills(name, matcher))) for name in decided.get(key, [])):
            return answer
    return None


def adjudication_items(
    machines: list[dict], human: list[dict], matcher: Matcher, prior: list[dict] | None = None
) -> list[dict]:
    """The pool to judge (C16), per ad: the human's own labels, and the skills any model found that the human labels
    lack (once per skill across models). Earlier decisions are filled in; new items are left as None."""
    prior_by_ad = {d["source_id"]: d for d in prior or []}
    out = []
    for ad in human:
        decided = prior_by_ad.get(ad["source_id"], {})
        h = [(s, label_skills(s, matcher)) for s in ad["skills"]]
        seen, written, items = [], set(), []
        for machine in machines:
            for item in machine[ad["source_id"]]["skills"]:
                ids = machine_skills(item, matcher)
                # list a skill once even if models name it differently: similar canonical names ("3D engines",
                # "3D game engines") or the same ad wording ("webbteknik" as web development / web technologies)
                if _norm(item["skill"]) in written or any(_agree((item, ids), y) for y in h + seen):
                    continue
                seen.append((item["canonical"], ids))
                written.add(_norm(item["skill"]))
                valid = _prior(item, ids, decided, matcher)
                items.append(
                    {"skill": item["canonical"], "as_written": item["skill"], "quote": item["quote"], "valid": valid}
                )
        dropped = set(decided.get("human_rejected", []))
        yours = [{"skill": s, "valid": "n" if s in dropped else "y"} for s in ad["skills"]]
        out.append({"source_id": ad["source_id"], "your_labels": yours, "candidates": items})
    return out


def collect(review: list[dict]) -> list[dict]:
    """A filled-in review file -> decisions per ad: accepted / rejected skills, the human's own rejected labels, and
    each decision by the ad's wording (`written`), so a later run that names the skill differently still finds it."""
    decisions = []
    for entry in review:
        items = entry["candidates"] + entry.get("your_labels", [])
        if bad := [c["skill"] for c in items if str(c["valid"]).strip().lower() not in ("y", "n", "true", "false")]:
            raise ValueError(f"{entry.get('ad', entry['source_id'])}: set valid to y or n for {bad}")
        yes = {c["skill"] for c in items if str(c["valid"]).strip().lower() in ("y", "true")}
        decisions.append(
            {
                "source_id": entry["source_id"],
                "accepted": [c["skill"] for c in entry["candidates"] if c["skill"] in yes],
                "rejected": [c["skill"] for c in entry["candidates"] if c["skill"] not in yes],
                "human_rejected": [c["skill"] for c in entry.get("your_labels", []) if c["skill"] not in yes],
                "written": {_norm(c["as_written"]): "y" if c["skill"] in yes else "n" for c in entry["candidates"]},
            }
        )
    return decisions


def merge_decisions(earlier: list[dict], new: list[dict]) -> list[dict]:
    """Decisions over rounds: a new answer on a skill replaces the old one; skills not judged again keep theirs."""
    by_ad = {d["source_id"]: d for d in earlier}
    for d in new:
        old = by_ad.get(d["source_id"], {})
        again = set(d["accepted"]) | set(d["rejected"])
        by_ad[d["source_id"]] = d | {
            "accepted": [s for s in old.get("accepted", []) if s not in again] + d["accepted"],
            "rejected": [s for s in old.get("rejected", []) if s not in again] + d["rejected"],
            "written": old.get("written", {}) | d["written"],
        }
    return list(by_ad.values())


def blind_ads(split: str | None) -> list[tuple[str, str]]:
    """The exact text the human labeller saw: everything below the front matter."""
    ads = []
    for path in sorted(BLIND_DIR.glob("*.md")):
        _, front, body = path.read_text().split("---", 2)
        meta = yaml.safe_load(front)
        if split in (None, meta["split"]):
            ads.append((str(meta["source_id"]), body.strip()))
    return ads


def sample(con: duckdb.DuckDBPyConnection, name: str, exclude: list[str]) -> int:
    """The same number of ads per (year, language), excluding `exclude`; fixed by a hash salted with the sample name."""
    path, per_cell = SAMPLES[name]
    con.execute(
        f"""copy (select source_id, y, language, headline, description from (
                select *, year(published_at) y, row_number() over (partition by year(published_at), language
                                                                   order by hash(source_id || '{name}')) rank
                from read_parquet('{config.ADS_PARQUET}')
                where language in ('sv', 'en') and not list_contains(?, source_id))
            where rank <= {per_cell} order by y, language, source_id)
        to '{path}' (format parquet)""",
        [exclude],
    )
    return con.sql(f"select count(*) from '{path}'").fetchall()[0][0]


def sample_ads(name: str) -> list[tuple[str, str]]:
    return duckdb.sql(
        f"select source_id, headline || chr(10) || chr(10) || description from '{SAMPLES[name][0]}'"
    ).fetchall()


def main() -> None:
    command = sys.argv[1]
    if command == "sample":  # draws the samples not drawn yet; each excludes the blind ads and every sample before it
        con, exclude = duckdb.connect(), [sid for sid, _ in blind_ads(None)]
        for name, (path, _) in SAMPLES.items():
            if not path.exists():
                print(f"{name}: {sample(con, name, exclude)} ads")
            exclude += [sid for sid, _ in sample_ads(name)]
        return
    model, matcher = (sys.argv[2] if len(sys.argv) > 2 else None), Matcher(load_dictionary()["skills"])
    if command == "blind":
        split = sys.argv[3] if len(sys.argv) > 3 else None
        machine, stats = label(model, blind_ads(split))
        human = [
            a for a in yaml.safe_load(LABELS.read_text()) if split in (None, a["split"]) and a["source_id"] in machine
        ]
        print(json.dumps(stats, indent=2))
        print("vs human labels:", json.dumps(agreement(machine, human, matcher)))
        if ADJUDICATED.exists():
            adjudicated = with_adjudication(human, yaml.safe_load(ADJUDICATED.read_text()))
            print("vs judged pool:", json.dumps(agreement(machine, adjudicated, matcher)))
    elif command == "vote":  # vote <k> <model> <model> [...]: k-of-n vote on the test ads (cached labels)
        k, ads = int(sys.argv[2]), blind_ads("test")
        machines = [label(m, ads)[0] for m in sys.argv[3:]]
        voted = vote(machines, k, matcher)
        human = [a for a in yaml.safe_load(LABELS.read_text()) if a["split"] == "test"]
        print("vs human labels:", json.dumps(agreement(voted, human, matcher)))
        adjudicated = with_adjudication(human, yaml.safe_load(ADJUDICATED.read_text()))
        print("vs judged pool:", json.dumps(agreement(voted, adjudicated, matcher)))
    elif command == "adjudicate":  # adjudicate <model> [<model> ...]: write the review list for the test ads
        ads = blind_ads("test")
        machines = [label(m, ads)[0] for m in sys.argv[2:]]
        human = [a for a in yaml.safe_load(LABELS.read_text()) if a["split"] == "test"]
        number = {sid: i + 1 for i, (sid, _) in enumerate(blind_ads(None))}  # the blind file each ad is in
        prior = yaml.safe_load(ADJUDICATED.read_text()) if ADJUDICATED.exists() else None
        items = adjudication_items(machines, human, matcher, prior)
        items = [{"ad": f"{number[e['source_id']]:02}.md"} | e for e in items]  # open that file to see the ad
        ADJUDICATION.write_text(
            "# Judge every item under evals/labeling_guide.md: valid y or n. Items still null are new; earlier\n"
            "# decisions are filled in. your_labels are your own labels, also judged. Quotes are from the ad.\n"
            + yaml.safe_dump(items, allow_unicode=True, sort_keys=False, width=120)
        )
        new = sum(c["valid"] is None for e in items for c in e["candidates"])
        print(
            f"{sum(len(e['candidates']) for e in items)} candidates ({new} new) in {len(items)} ads -> {ADJUDICATION}"
        )
    elif command == "adjudicated":  # collect the human's decisions, added to earlier rounds; no quotes leave data/
        earlier = yaml.safe_load(ADJUDICATED.read_text()) if ADJUDICATED.exists() else []
        decisions = merge_decisions(earlier, collect(yaml.safe_load(ADJUDICATION.read_text())))
        ADJUDICATED.write_text(yaml.safe_dump(decisions, allow_unicode=True, sort_keys=False))
        n = {k: sum(len(d[k]) for d in decisions) for k in ("accepted", "rejected", "human_rejected")}
        print(
            f"{n['accepted']} accepted, {n['rejected']} rejected, {n['human_rejected']} own labels dropped",
            f"(all rounds) -> {ADJUDICATED}",
        )
    elif command == "machine":
        name = sys.argv[3]
        machine, stats = label(model, sample_ads(name))
        out = Path(f"evals/labels/machine_{name}_{model.replace('/', '__')}.yaml")
        rows = [
            {"source_id": s} | lab | {"skills": [{k: i[k] for k in ("skill", "canonical")} for i in lab["skills"]]}
            for s, lab in machine.items()
        ]  # quotes are ad text: they stay in data/
        out.write_text(yaml.safe_dump(rows, allow_unicode=True))
        print(json.dumps(stats, indent=2), f"\n{len(machine)} labelled ads -> {out}")
    elif command == "candidates":
        name = sys.argv[3] if len(sys.argv) > 3 else "discovery"
        machine, _ = label(model, sample_ads(name))  # cached: costs nothing after `machine <model> <name>`
        rows = candidates(machine, matcher)
        lines = [f"{c}\t{n}\t" + "; ".join(f"{w} ({k})" for w, k in seen.most_common()) for c, n, seen in rows]
        CANDIDATES.write_text("canonical\tads\twordings\n" + "\n".join(lines) + "\n")
        total = sum(len(lab["skills"]) for lab in machine.values())
        unmapped = sum(sum(seen.values()) for _, _, seen in rows)
        print(f"{unmapped} of {total} skill labels ({unmapped / total:.0%}) map to no dictionary skill")
        print(f"{len(rows)} canonical names, {sum(n >= 3 for _, n, _ in rows)} in 3+ ads -> {CANDIDATES}")


if __name__ == "__main__":
    main()
