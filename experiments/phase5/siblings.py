"""Phase 5: find the right skill when many similar skills compete.

Usage:
  python siblings.py run  <skillret_dir> <out_json>
  python siblings.py gate <catalog_json> <run_json> <out_json>

Data: the SkillRet train pool only, reduced to one skill per name (9,168 skills), as in an installed library. Requests
have one relevant skill: in multi-skill requests many labels are unrelated to the text, so they hide the effect.
Each request is scored in full, and "thinned" to 8 random distinct words, a stand-in for short messages. A target is
crowded when its nearest other skill has a TF-IDF cosine >= 0.50 (the "hard" class of phase 0, similarity.py).
Settings were chosen on 1,500 tuning requests (docs/PLAN.md 4.13); `run` reads 4,000 other requests, once.

Rule, fixed before `run`. All differences are paired Recall@5 with 95 % bootstrap intervals.
  1. "weights" is adopted over "current" when the interval is above zero on crowded thinned requests, no interval of
     the four train sets (crowded or not, full or thinned) is below zero, and the short EN and TR sets each lose at
     most 2 points.
  2. "weights_stem" is adopted over "weights" (or over "current" if step 1 fails) by the same test.
  3. Veto: `gate` scores the 30 gate prompts once. If target-or-twin in the top 5 falls by 3 or more, src/ stays as it
     is and the user decides. SkillRet requests were generated from skill bodies and a higher body weight may only fit
     that; the gate prompts were not.
"""
import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src")] + [str(ROOT / "experiments" / p) for p in ("phase0", "phase1", "phase2")]
from compare import bootstrap, read_jsonl  # noqa: E402
from fields import body_of  # noqa: E402
from route_my_skills.bm25f import BM25F  # noqa: E402
from route_my_skills.text import tokens  # noqa: E402
from similarity import HARD_MIN, nearest  # noqa: E402

SEED = 20261231
TUNE, REPORT, THIN_WORDS = 1500, 4000, 8
CURRENT = {"name": (3.0, 0.5), "description": (1.0, 0.75), "body": (0.1, 0.75)}
WEIGHTS = {"name": (3.0, 0.5), "description": (1.0, 0.75), "body": (0.2, 1.0)}
METHODS = {"current": (CURRENT, 1.2, False), "weights": (WEIGHTS, 0.8, False), "weights_stem": (WEIGHTS, 0.8, True)}
KS = (1, 3, 5, 20)


def stem(w):
    """Light English suffix stripping: plural -s / -ies, then -ing / -ed, then a final -e."""
    if len(w) > 4 and w.endswith("ies"):
        w = w[:-3] + "y"
    elif len(w) > 3 and w.endswith("s") and w[-2] not in "sui":
        w = w[:-1]
    for suffix in ("ing", "ed"):
        base = w[: -len(suffix)]
        if w.endswith(suffix) and len(base) >= 3 and any(c in "aeiouy" for c in base):
            w = base[:-1] if base[-1] == base[-2] and base[-1] not in "lsz" else base
            break
    return w[:-1] if len(w) > 3 and w.endswith("e") else w


def words(text, stemmed):
    return [stem(t) for t in tokens(text)] if stemmed else tokens(text)


def library(rows):
    """One skill per name, the first in file order."""
    seen, out = set(), []
    for s in rows:
        name = s["name"].strip().lower()
        if name not in seen and (s.get("description") or "").strip():
            seen.add(name)
            out.append(s)
    return out


def ranks(method, skills, items):
    """The target's rank for each (request words, target). Ties go to the target."""
    fields, k1, stemmed = METHODS[method]
    model = BM25F(fields, k1)
    for s in skills:
        model.add({"name": words(s["name"].replace("-", " "), stemmed), "description": words(s["description"], stemmed),
                   "body": words(body_of(s), stemmed)})
    needed = {w for text, _ in items for w in words(text, stemmed)}
    impact = {t: (np.array(d), np.array(s)) for t, d, s in model.impacts() if t in needed}
    out = []
    for text, targets in items:
        score = np.zeros(len(skills))
        for w in dict.fromkeys(words(text, stemmed)):
            if w in impact:
                score[impact[w][0]] += impact[w][1]
        best = max(score[t] for t in targets)
        out.append(int((score > best).sum()) + 1 if best > 0 else 10 ** 6)
    return out


def score_all(skills, items):
    with ProcessPoolExecutor(3) as pool:
        jobs = {m: pool.submit(ranks, m, skills, items) for m in METHODS}
        return {m: np.array(j.result()) for m, j in jobs.items()}


def passes(diff):
    train = [diff[s] for s in diff if not s.startswith("short")]
    return (diff["crowded_thin"][1] > 0 and not any(d[2] < 0 for d in train)
            and all(diff[s][0] >= -2 for s in ("short_en", "short_tr")))


def cmd_run(root, out):
    data, phase1 = Path(root) / "data", ROOT / "experiments" / "phase1"
    skills = library(read_jsonl(data / "skills" / "train.jsonl"))
    pos, rel = {s["id"]: i for i, s in enumerate(skills)}, {}
    for r in read_jsonl(data / "qrels" / "train.jsonl"):
        rel.setdefault(r["query_id"], []).append(pos.get(r["skill_id"]))
    queries = {q["id"]: q["query"] for q in read_jsonl(data / "queries" / "train.jsonl")
               if None not in rel.get(q["id"], [None])}
    short = json.loads((phase1 / "short_en_tr.json").read_text(encoding="utf-8"))["items"]
    used = {i["query_id"] for i in short}
    for p in (phase1 / "results" / "compare_train_2000.json", ROOT / "experiments/phase2/results/fields_run.json"):
        r = json.loads(p.read_text(encoding="utf-8"))
        used |= set(r.get("query_ids") or r["tune_query_ids"])
    free = sorted(q for q in queries if q not in used)
    random.Random(SEED).shuffle(free)
    ids = [q for q in free if len(rel[q]) == 1][TUNE:TUNE + REPORT]

    def thin(q):
        w, r = list(dict.fromkeys(tokens(queries[q]))), random.Random(q)
        return " ".join(w[i] for i in sorted(r.sample(range(len(w)), min(THIN_WORDS, len(w)))))

    near = nearest(skills, k=1, only={skills[rel[q][0]]["name"] for q in ids})
    crowded = np.array([near[skills[rel[q][0]]["name"]][0][1] >= HARD_MIN for q in ids])
    kept = [i for i in short if None not in rel[i["query_id"]]]  # a target can be lost to a skill with the same name
    items = [(queries[q], rel[q]) for q in ids] + [(thin(q), rel[q]) for q in ids]
    items += [(i["en"], rel[i["query_id"]]) for i in kept] + [(i["tr"], rel[i["query_id"]]) for i in kept]
    rank, n, k = score_all(skills, items), len(ids), len(kept)
    sets = {"crowded_full": np.flatnonzero(crowded), "other_full": np.flatnonzero(~crowded),
            "crowded_thin": n + np.flatnonzero(crowded), "other_thin": n + np.flatnonzero(~crowded),
            "short_en": np.arange(2 * n, 2 * n + k), "short_tr": np.arange(2 * n + k, 2 * n + 2 * k)}
    res = {"skills": len(skills), "query_ids": ids, "n": {s: len(i) for s, i in sets.items()},
           "recall": {m: {s: {f"@{c}": round(100 * float((r[i] <= c).mean()), 1) for c in KS} for s, i in sets.items()}
                      for m, r in rank.items()}, "diff_recall@5_95ci": {}, "adopted": "current"}

    def diff(a, b):
        hit_a, hit_b = 1.0 * (rank[a] <= 5), 1.0 * (rank[b] <= 5)
        d = {s: [round(100 * x, 2) for x in bootstrap(hit_a[i], hit_b[i])] for s, i in sets.items()}
        res["diff_recall@5_95ci"][f"{a} - {b}"] = d
        return d

    for m in ("weights", "weights_stem"):
        if passes(diff(m, res["adopted"])):
            res["adopted"] = m
    Path(out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps({a: b for a, b in res.items() if a != "query_ids"}, indent=1))


def cmd_gate(catalog, run, out):
    skills = json.loads(Path(catalog).read_text(encoding="utf-8"))["skills"]
    prompts = json.loads((ROOT / "experiments/phase0/gate_prompts.json").read_text(encoding="utf-8"))["prompts"]
    pos = {s["name"]: i for i, s in enumerate(skills)}
    adopted = json.loads(Path(run).read_text(encoding="utf-8"))["adopted"]
    items = [(p["text"], [pos[p["target"]]]) for p in prompts]
    items += [(p["text"], [pos[n] for n in {p["target"], *p["accepted"]}]) for p in prompts]
    n, res = len(prompts), {"adopted": adopted, "top": {}, "ranks": {}}
    for m, r in score_all(skills, items).items():
        res["ranks"][m] = {p["id"]: [int(r[i]), int(r[n + i])] for i, p in enumerate(prompts)}
        res["top"][m] = {
            f"{lang}_{kind}_top{k}": sum(int(r[o + i]) <= k for i, p in enumerate(prompts) if p["lang"] == lang)
            for lang in ("en", "tr") for o, kind in ((0, "target"), (n, "target_or_twin")) for k in (3, 5, 10)}
    top5 = {m: t["en_target_or_twin_top5"] + t["tr_target_or_twin_top5"] for m, t in res["top"].items()}
    res["veto"] = top5[adopted] <= top5["current"] - 3
    Path(out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps({a: b for a, b in res.items() if a != "ranks"}, indent=1))


if __name__ == "__main__":
    {"run": cmd_run, "gate": cmd_gate}[sys.argv[1]](*sys.argv[2:])
