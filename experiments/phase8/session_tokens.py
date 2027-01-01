"""Token use over a 20-turn session: normally installed skills vs the hook (PLAN 4.17).

A calculation from recorded numbers, not a measured session. No model call.
Usage: session_tokens.py <SkillRet skills train.jsonl> <3,000-skill catalog.json> [out.json]
"""
import json
import random
import statistics
import sys
from pathlib import Path

BUDGET_1M = 30_000  # characters; Claude Code's own warning at a 1M window (1%)
BUDGETS = {"1M window, 1%": BUDGET_1M, "200k window, 1%": BUDGET_1M // 5, "1M window, 10%": BUDGET_1M * 10}
MAX_DESCRIPTION = 1_536  # skillListingMaxDescChars default
DESCRIPTION_CHARS_PER_TOKEN = 4.0  # assumption, checked by the 400-skill prediction
LISTING_400 = 23_602 - 14_414  # phase0 diag_b - diag_a, first request
LISTING_3000 = 26_363  # phase0 scale probe
TOLERANCE = 0.15
SIZES = [10, 25, 50, 100, 200, 400, 1_000, 3_000, 10_000]
TURNS = 20
# (tokens sent once at the start, tokens added every turn)
ROUTER = {
    "hook only, estimated": (0, 300),
    "hook + search tool, tool part sent once": (430, 300),
    "hook + search tool, all of it every turn": (0, 730),
}
# USD per million tokens (cache write 5m, cache write 1h, cache read); platform.claude.com, 2026-12-31
PRICES = {
    "Opus 5.6": (5.0, 8.0, 0.20),
    "Sonnet 5.6": (2.5, 4.0, 0.10),
    "Haiku 5.5 (prompt <= 100k)": (0.125, 0.20, 0.01),
    "Fable 5.2": (10.0, 16.0, 0.20),
}


def listing_chars(skills, budget):
    """(name characters, description characters) in the listing. Names always stay."""
    names = sum(len(s["name"]) for s in skills)
    descriptions = sum(min(len(s["description"]), MAX_DESCRIPTION) for s in skills)
    return names, min(descriptions, max(0, budget - names))


def listing_tokens(skills, budget, name_rate):
    names, descriptions = listing_chars(skills, budget)
    return names * name_rate + descriptions / DESCRIPTION_CHARS_PER_TOKEN


def mean_context(fixed, per_turn, turns=TURNS):
    """Average tokens held in context over the session's turns."""
    return fixed + per_turn * (turns + 1) / 2


def cost(fixed, per_turn, write, read, turns=TURNS, requests=1, cold=()):
    """USD for these tokens only. `cold`: turns whose first request finds the cache expired."""
    total, held = 0.0, 0
    for turn in range(1, turns + 1):
        new = per_turn + (fixed if turn == 1 else 0)
        total += new * write + held * (write if turn in cold else read)
        held += new
        total += held * read * (requests - 1)
    return total / 1e6


def break_even(points, value):
    """Smallest catalog size whose listing reaches `value`, linear between points; None if never."""
    if points[0][1] >= value:
        return points[0][0]
    for (n0, y0), (n1, y1) in zip(points, points[1:]):
        if y0 < value <= y1:
            return round(n0 + (n1 - n0) * (value - y0) / (y1 - y0))
    return None


def main(pool_path, catalog_path, out=None):
    catalog = json.loads(Path(catalog_path).read_text(encoding="utf-8"))["skills"]
    with open(pool_path, encoding="utf-8") as f:
        pool = [json.loads(line) for line in f]
    name_rate = LISTING_3000 / listing_chars(catalog, BUDGET_1M)[0]
    samples = [random.Random(seed).sample(pool, max(SIZES)) for seed in range(20)]

    def curve(budget, sizes=SIZES):
        return [(n, statistics.mean(listing_tokens(s[:n], budget, name_rate) for s in samples)) for n in sizes]

    predicted = curve(BUDGET_1M, [400])[0][1]
    error = predicted / LISTING_400 - 1
    result = {"name_tokens_per_char": round(name_rate, 3), "name_chars_3000": listing_chars(catalog, BUDGET_1M)[0],
              "listing_400": {"measured": LISTING_400, "predicted": round(predicted), "error": round(error, 3)},
              "passed": abs(error) <= TOLERANCE}
    if result["passed"]:
        result["router_mean_context"] = {k: mean_context(*v) for k, v in ROUTER.items()}
        result["router_final_context"] = {k: f + h * TURNS for k, (f, h) in ROUTER.items()}
        result["budgets"] = {}
        for label, budget in BUDGETS.items():
            points = curve(budget)
            rows = {"listing_tokens": {n: round(y) for n, y in points}, "break_even_context": {}, "break_even_cost": {}}
            for scenario, (fixed, per_turn) in ROUTER.items():
                rows["break_even_context"][scenario] = break_even(points, mean_context(fixed, per_turn))
                for model, (w5, w1h, read) in PRICES.items():
                    for ttl, write in (("5m", w5), ("1h", w1h)):
                        for requests in (1, 5):
                            for cold in ((), (6, 11, 16)):
                                args = dict(write=write, read=read, requests=requests, cold=cold)
                                # listing cost is linear in its tokens
                                equal = cost(fixed, per_turn, **args) / cost(1, 0, **args)
                                key = f"{model} | {ttl} | {requests} req/turn | {len(cold)} expiries"
                                rows["break_even_cost"].setdefault(scenario, {})[key] = {
                                    "equal_listing_tokens": round(equal), "skills": break_even(points, equal)}
            result["budgets"][label] = rows
    text = json.dumps(result, indent=1, ensure_ascii=False)
    if out:
        Path(out).write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main(*sys.argv[1:])
