"""Checkpoint 5: how well models use the MCP server (CLAUDE.md §5.3 item 4, DECISIONS C31).

Each approved question in evals/agent_questions.yaml is asked cold to each model over OpenRouter, with the server's
tools and instructions; the tool calls run on the real server, in-process, over the MCP protocol. Scored:
- tool choice: every expected tool was called without an error
- arguments: what the server RESOLVED matches `expect` (skills, categories, filters, granularity, date range)
- number fidelity: every number in the answer is in a tool result (or a calendar sum of one: quarters into a
  year); a number may also be arithmetic on numbers the answer quotes, or a marked change ("+3.2 pp", "4x") within
  one skill's series. "%" numbers are only compared with percentages; "about" allows 10%
The `say` items are printed for reading. Transcripts are cached in data/agent_eval/<model>/<version>/<id>.json; the
version hashes the instructions, tool descriptions and question, so a rerun only pays for what changed.

Run: uv run python evals/agent_eval.py <model> [<model> ...] [--only q01,q02] [--max-cost 2.0]
"""

import hashlib
import json
import re
import sys
from pathlib import Path

import anyio
import yaml
from mcp import Client

from se_jobmarket_mcp import config
from se_jobmarket_mcp.llm import chat
from se_jobmarket_mcp.server import INSTRUCTIONS, create_server

QUESTIONS = Path("evals/agent_questions.yaml")
OUT = Path("data/agent_eval")
MAX_TURNS = 8
PARALLEL = 4


# --- scoring (pure functions, tested in tests/test_agent_eval.py) ------------------------------------------------


def _ok_trends(calls: list[dict]) -> list[dict]:
    return [c["result"] for c in calls if c["tool"] == "skill_trends" and not c["error"] and c["result"]]


def check_tools(expect: dict, calls: list[dict]) -> bool:
    if expect.get("tools") == "any":
        return True
    return all(any(c["tool"] == t and not c["error"] for c in calls) for t in expect.get("tools", []))


def _as_list(value) -> list:
    return value if isinstance(value, list) else [value]


def check_args(expect: dict, calls: list[dict]) -> list[str]:
    """What the expected arguments miss in the successful skill_trends calls; [] when all are met."""
    results, misses = _ok_trends(calls), []
    if expect.get("tools") == "any" or "skill_trends" not in expect.get("tools", []):
        return misses
    skills = {s["id"] for r in results for s in r["skills"]}
    categories = {c["id"] for r in results for c in r.get("categories", [])}
    misses += [f"skill {s}" for s in expect.get("skills", []) if s not in skills]
    misses += [f"category {c}" for c in expect.get("categories", []) if c not in categories]
    for key in ("region", "occupation", "industry"):
        for value in _as_list(expect.get(key, [])):
            if not any(r["filters"].get(key, {}).get("id") == value for r in results):
                misses.append(f"{key} {value}")
    for value in _as_list(expect.get("seniority", [])):
        if not any(r["filters"].get("seniority") == value for r in results):
            misses.append(f"seniority {value}")
    if name := expect.get("employer"):
        if not any(name in r["filters"].get("employer", {}).get("names", []) for r in results):
            misses.append(f"employer {name}")
    if g := expect.get("granularity"):
        if not any(r["granularity"] == g for r in results):
            misses.append(f"granularity {g}")
    if f := expect.get("from"):
        if not any(r["from_month"] <= str(f) for r in results):
            misses.append(f"from {f}")
    if t := expect.get("to"):
        if not any(r["to_month"] >= str(t) for r in results):
            misses.append(f"to {t}")
    return misses


_MONTHS = (
    "january|february|march|april|may|june|july|august|september|october|november|december|"
    "januari|februari|mars|maj|juni|juli|augusti|oktober|jan|feb|mar|apr|jun|jul|aug|sept?|oct|okt|nov|dec"
)
_SPACE = "[    ]"  # thousands separators: space, no-break, narrow no-break, thin
_DATE = re.compile(
    rf"\d{{4}}[-‑]\d{{2}}(?:[-‑]\d{{2}})?(?!\d)|\d{{4}}[-‑]Q\d|Q\d{_SPACE}*\d{{4}}|\bQ\d\b"
    rf"|\b\d{{1,2}}\.?{_SPACE}+(?:{_MONTHS})\b|\b(?:{_MONTHS})\.?{_SPACE}+\d{{1,2}}\b",
    re.IGNORECASE,
)
_NUMBER = re.compile(
    rf"(?<![\w.,])([-+−]?)(\d{{1,3}}(?:{_SPACE}\d{{3}})+(?![\d])|[1-9]\d{{0,2}}(?:,\d{{3}})+(?![\d,])|\d+(?:[.,]\d+)?)"
    rf"{_SPACE}*(%|pp\b|percentage points?|procentenheter|[-‑]?fold\b|x\b|×|times|gånger|[-‑]?faldig\w*|k\b)?",
    re.IGNORECASE,
)
_APPROX = re.compile(
    r"(?:about|around|roughly|nearly|almost|approximately|some|~|≈|\\approx|cirka|ca\.?|ungefär|drygt|nästan)\s*$",
    re.IGNORECASE,
)
_CHANGE_UNITS = ("pp", "percentage point", "procentenhet", "fold", "x", "×", "times", "gånger", "faldig")


def numbers_in(text: str) -> list[tuple[float, int, str, str, bool]]:
    """(value, decimals shown, unit, text, approximate?) of the numbers worth checking: not years, dates, quarters
    or small counts. "Approximate" = preceded by "about", "roughly", "~" and the like."""
    found, text = [], _DATE.sub(" ", text.replace("**", ""))
    for m in _NUMBER.finditer(text):
        sign, raw, unit = m[1], m[2], (m[3] or "").lower().lstrip("-‑")
        grouped = re.fullmatch(rf"[1-9]\d{{0,2}}(?:(?:{_SPACE}|,)\d{{3}})+", raw)
        digits = re.sub(rf"(?:{_SPACE}|,)", "", raw) if grouped else raw.replace(",", ".")
        value = float(digits) * (-1 if sign in ("-", "−") else 1)
        decimals = len(digits.split(".")[1]) if "." in digits else 0
        approx = bool(_APPROX.search(text[max(0, m.start() - 15) : m.start()]))
        if unit == "k":  # "~31 k ads"
            value, decimals, unit, approx = value * 1000, 0, "", True
        if not unit and decimals == 0 and (abs(value) <= 12 or 1990 <= value <= 2030):
            continue  # list numbering, "3 skills", years
        found.append((value, decimals, unit, m[0].strip(), approx))
    return found


def _groups(labels: list[str]) -> list[list[int]]:
    """Groups of periods an answer may add up: the whole range, quarters into years, months into quarters and
    years. Not arbitrary runs: those make almost any number match."""
    keys = [lambda p: p[:4]]
    if labels and len(labels[0]) == 7 and labels[0][4] == "-" and labels[0][5].isdigit():  # months "2025-03"
        keys.append(lambda p: (p[:4], (int(p[5:7]) - 1) // 3))
    groups = [list(range(len(labels)))] if len(labels) > 1 else []  # the whole range: "24.5% of all its ads"
    for key in keys:
        by: dict = {}
        for i, p in enumerate(labels):
            by.setdefault(key(p), []).append(i)
        groups += [g for g in by.values() if len(g) > 1]
    return groups


def _values(result, pct: list[float], count: list[float], series: dict[str, list[float]]) -> None:
    """The numbers in a tool result: percentages (shares x 100), counts and other plain numbers, and per skill its
    shares in period order (for "+5 pp" style changes); for skill_trends also the calendar-group sums."""
    if isinstance(result, dict) and isinstance(result.get("series"), list) and result["series"]:  # skill_trends
        periods = result["series"]
        totals = [p["total_ads"] for p in periods]
        count += totals
        for name in periods[0]["skills"]:
            hits = [p["skills"][name]["ads_with_skill"] for p in periods]
            shares = [p["skills"][name]["share"] for p in periods if p["skills"][name]["share"] is not None]
            series.setdefault(name, []).extend(100 * s for s in shares)
            pct += [100 * s for s in shares]
            count += hits + shares
            for g in _groups([p["period"] for p in periods]):
                h, t = sum(hits[i] for i in g), sum(totals[i] for i in g)
                count += [h, t]
                pct += [100 * h / t] if t else []
        _values({k: v for k, v in result.items() if k != "series"}, pct, count, series)
    elif isinstance(result, dict):
        for v in result.values():
            _values(v, pct, count, series)
    elif isinstance(result, list):
        count.append(float(len(result)))  # "the 13 skills in the category"
        for v in result:
            _values(v, pct, count, series)
    elif isinstance(result, (int, float)) and not isinstance(result, bool):
        count.append(float(result))
        if isinstance(result, float) and 0 <= result <= 1:
            pct.append(100 * result)
    elif isinstance(result, str):  # warnings: "41% of the ads ...", "Fewer than 30 ads"
        pct += [v for v, _, unit, *_ in numbers_in(result) if unit == "%"]
        count += [v for v, *_ in numbers_in(result)]


def _close(value: float, decimals: int, candidate: float, approximate: bool = False) -> bool:
    tolerance = max(0.5 * 10**-decimals, 0.1 * abs(value) if approximate else 0)
    return abs(candidate - value) <= tolerance + 1e-9


def _changes(values: list[float]) -> list[float]:
    """Differences, ratios and percent changes between two values."""
    out = []
    for a in values:
        for b in values:
            out += [abs(b - a)] + ([b / a, abs(b / a - 1) * 100] if a else [])
    return out


def _shown_results(answer: str) -> set[str]:
    """Numbers the answer shows as the result of arithmetic: right after "=", "≈" or "÷"."""
    text = _DATE.sub(" ", answer.replace("**", ""))
    return {
        m[0].strip()
        for m in _NUMBER.finditer(text)
        if re.search(r"(?:=|≈|\\approx|÷)\s*[-+−]?$", text[max(0, m.start() - 12) : m.start()])
    }


def untraced(answer: str, calls: list[dict]) -> list[str]:
    """Numbers in the answer that no tool result gives. A number may also be a change ("+5 pp", "2.5x") within one
    skill's series, or shown arithmetic on numbers the answer itself quotes ("0.0698 / 0.0009 ≈ 77.6")."""
    pct, count, series = [], [], {}
    for c in calls:
        if not c["error"]:
            _values(c["result"], pct, count, series)
    found, traced, misses = numbers_in(answer), [], []
    for value, decimals, unit, _, approx in found:
        candidates = pct if unit == "%" else pct + count
        if any(_close(abs(value), decimals, v, approx) for v in candidates):
            traced.append(abs(value))
    quoted, shown = _changes(traced), _shown_results(answer)
    for value, decimals, unit, text, approx in found:
        candidates = pct if unit == "%" else pct + count
        if any(_close(abs(value), decimals, v, approx) for v in candidates):
            continue
        if text in shown and any(_close(abs(value), decimals, v) for v in quoted):  # shown sums, exact to the digit
            continue
        marked = any(u in unit for u in _CHANGE_UNITS) or text.startswith(("+", "-", "−"))
        if marked and any(_close(abs(value), decimals, v, approx) for vs in series.values() for v in _changes(vs)):
            continue
        misses.append(text)
    return misses


# --- running ------------------------------------------------------------------------------------------------------


def _openai_tools(tools) -> list[dict]:
    return [
        {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.input_schema}}
        for t in tools
    ]


async def ask(client: Client, model: str, tools: list[dict], question: str) -> dict:
    messages = [{"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": question}]
    calls, cost = [], 0.0
    for turn in range(MAX_TURNS):
        message, usage = await anyio.to_thread.run_sync(chat, model, messages, tools)
        cost += usage.get("cost", 0.0)
        messages.append({k: message[k] for k in ("role", "content", "tool_calls") if message.get(k) is not None})
        if not message.get("tool_calls"):
            return {"answer": message.get("content") or "", "calls": calls, "cost": cost, "turns": turn + 1}
        for tc in message["tool_calls"]:
            name = tc["function"]["name"]
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
                result = await client.call_tool(name, args)
                text = result.content[0].text if result.content else ""
                record = {"tool": name, "args": args, "error": result.is_error, "result": result.structured_content}
            except Exception as e:  # malformed arguments: the model sees the error, as in a real client
                text, record = f"Error: {e}", {"tool": name, "args": None, "error": True, "result": None}
            if record["error"]:
                record["message"] = text
            calls.append(record)
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": text})
    return {"answer": "", "calls": calls, "cost": cost, "turns": MAX_TURNS, "stopped": "max turns"}


def _version(tools: list[dict], question: str) -> str:
    return hashlib.sha256(json.dumps([INSTRUCTIONS, tools, question], sort_keys=True).encode()).hexdigest()[:8]


async def evaluate(model: str, questions: list[dict], max_cost: float) -> list[dict]:
    async with Client(create_server(config.DB_PATH)) as client:
        tools = _openai_tools((await client.list_tools()).tools)
        spent, rows, limiter = 0.0, [], anyio.Semaphore(PARALLEL)

        async def one(q: dict) -> None:
            nonlocal spent
            path = OUT / model.replace("/", "__") / _version(tools, q["question"]) / f"{q['id']}.json"
            if path.exists():
                run = json.loads(path.read_text())
            else:
                async with limiter:
                    if spent > max_cost:
                        return
                    try:
                        run = await ask(client, model, tools, q["question"])
                    except Exception as e:  # one failing provider call must not stop the run; it scores as a miss
                        run = {"answer": "", "calls": [], "cost": 0.0, "turns": 0, "stopped": f"error: {e}"}
                    spent += run["cost"]
                    if not run.get("stopped", "").startswith("error"):
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text(json.dumps(run, ensure_ascii=False, indent=1, default=str))
            rows.append({"id": q["id"], "question": q["question"], "expect": q["expect"], "say": q.get("say"), **run})

        async with anyio.create_task_group() as tg:
            for q in questions:
                tg.start_soon(one, q)
    return sorted(rows, key=lambda r: r["id"])


def report(model: str, rows: list[dict]) -> None:
    tool_ok = arg_ok = num_ok = 0
    print(f"\n## {model}: {len(rows)} questions, ${sum(r['cost'] for r in rows):.4f}")
    for r in rows:
        tools = check_tools(r["expect"], r["calls"])
        args = check_args(r["expect"], r["calls"])
        nums = untraced(r["answer"], r["calls"])
        tool_ok, arg_ok, num_ok = tool_ok + tools, arg_ok + (not args), num_ok + (not nums)
        flags = ([] if tools else ["TOOL"]) + ([f"ARGS {', '.join(args)}"] if args else [])
        flags += ([f"NUMBERS {nums[:6]}"] if nums else []) + ([r["stopped"]] if r.get("stopped") else [])
        called = ", ".join(f"{c['tool']}{'!' if c['error'] else ''}" for c in r["calls"]) or "no tools"
        print(f"{r['id']} [{called}] {'; '.join(flags) or 'ok'}")
        if r.get("say"):
            print(f"     say: {r['say']}\n     answer: {' '.join(r['answer'].split())[:400]}")
    n = len(rows)
    print(
        f"tool choice {tool_ok}/{n} ({tool_ok / n:.0%}), arguments {arg_ok}/{n} ({arg_ok / n:.0%}), "
        f"number fidelity {num_ok}/{n} ({num_ok / n:.0%})"
    )


def main() -> None:
    args = sys.argv[1:]
    only = set(args[args.index("--only") + 1].split(",")) if "--only" in args else None
    max_cost = float(args[args.index("--max-cost") + 1]) if "--max-cost" in args else 2.0
    models = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or not args[i - 1].startswith("--"))]
    questions = [q for q in yaml.safe_load(QUESTIONS.read_text())["questions"] if q["approved"] == "y"]
    questions = [q for q in questions if not only or q["id"] in only]
    for model in models:
        report(model, anyio.run(evaluate, model, questions, max_cost))


if __name__ == "__main__":
    main()
