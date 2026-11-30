"""Checkpoint 0: how often do JobTech skill tags catch a tool when the ad text mentions it?
Text mention (word-boundary regex) is a proxy for 'the ad asks for it', not a gold label."""
import json, random, re, sys
from collections import Counter

# name -> (text regex, tag regex). Case-insensitive unless the pattern starts with (?-i).
TERMS = {
    "python": (r"\bpython\b", r"^python"),
    "java": (r"\bjava\b(?!\s*script)", r"^java$"),
    "sql": (r"\bsql\b", r"\bsql\b"),
    "kubernetes": (r"\bkubernetes\b|\bk8s\b", r"kubernetes"),
    "docker": (r"\bdocker\b", r"docker"),
    "terraform": (r"\bterraform\b", r"terraform"),
    "dbt": (r"(?-i:\bdbt\b)|\bdata build tool\b", r"^dbt|data build tool"),
    "airflow": (r"\bairflow\b", r"airflow"),
    "spark": (r"\b(apache |py)?spark\b", r"spark"),
    "databricks": (r"\bdatabricks\b", r"databricks"),
    "snowflake": (r"\bsnowflake\b", r"snowflake"),
    "kafka": (r"\bkafka\b", r"kafka"),
    "aws": (r"\baws\b|amazon web services", r"^aws|amazon web services"),
    "azure": (r"\bazure\b", r"azure"),
    "gcp": (r"\bgcp\b|google cloud", r"gcp|google cloud"),
    "power bi": (r"\bpower ?bi\b", r"power ?bi"),
    "pytorch": (r"\bpytorch\b", r"pytorch"),
    "tensorflow": (r"\btensorflow\b", r"tensorflow"),
    "machine learning": (r"machine learning|maskininlärning", r"machine learning|maskininlärning"),
    "llm": (r"(?-i:\bLLMs?\b)|large language model|stora språkmodeller", r"\bllm|language model|språkmodell"),
    "generative ai": (r"generative ai|generativ ai|\bgenai\b|gen ai\b", r"generativ|genai"),
    "rag": (r"(?-i:\bRAG\b)|retrieval.augmented", r"^rag$|retrieval"),
    "langchain": (r"\blangchain\b", r"langchain"),
    "langgraph": (r"\blanggraph\b", r"langgraph"),
    "mcp (model context protocol)": (r"model context protocol|(?-i:\bMCP\b)", r"model context|^mcp$"),
    "ai agents": (r"\bai.?agent|agentic|\bagenter\b", r"agent"),
}
COMPILED = {k: (re.compile(t, re.I), re.compile(g, re.I)) for k, (t, g) in TERMS.items()}

def tags(ad):
    kw = ad.get("keywords") or {}
    return [s.lower() for s in ((kw.get("enriched") or {}).get("skill") or []) + ((kw.get("extracted") or {}).get("skill") or [])]

def text(ad):
    return (ad.get("headline") or "") + "\n" + ((ad.get("description") or {}).get("text") or "")

def coverage(path):
    ads = [json.loads(l) for l in open(path)]
    vocab = Counter(t for a in ads for t in tags(a))
    print(f"\n### {path}: {len(ads)} Data/IT ads, {len(vocab)} distinct tag strings")
    print(f"| term | ads mentioning (text) | of those tagged | tag recall | tag exists in vocab |")
    print("|---|---:|---:|---:|---|")
    for k, (t_re, g_re) in COMPILED.items():
        hit = [a for a in ads if t_re.search(text(a))]
        tagged = sum(1 for a in hit if any(g_re.search(x) for x in tags(a)))
        in_vocab = any(g_re.search(x) for x in vocab)
        rec = f"{100*tagged/len(hit):.0f}%" if hit else "n/a"
        print(f"| {k} | {len(hit)} | {tagged} | {rec} | {'yes' if in_vocab else 'NO'} |")
    return ads

def sample50(ads, seed=0):
    random.seed(seed)
    s = random.sample(ads, 50)
    m = c = 0; per_ad = []
    for a in s:
        found = [k for k, (t_re, _) in COMPILED.items() if t_re.search(text(a))]
        caught = [k for k in found if any(COMPILED[k][1].search(x) for x in tags(a))]
        m += len(found); c += len(caught)
        per_ad.append((a["original_id"], len(tags(a)), found, caught))
    print(f"\n50-ad random sample: {m} term mentions, {c} caught by tags ({100*c/max(m,1):.0f}%); "
          f"ads with >=1 mention: {sum(1 for p in per_ad if p[2])}, mean tags/ad {sum(p[1] for p in per_ad)/50:.1f}")
    for oid, nt, f, cg in per_ad:
        if set(f) - set(cg):
            print(f"  ad {oid}: missed {sorted(set(f)-set(cg))}")

for p in sys.argv[1:]:
    ads = coverage(p)
sample50(ads)
