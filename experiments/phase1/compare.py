"""Compare BM25F, multilingual-e5-small int8 and their RRF hybrid on a fixed query set.

Usage:
  python compare.py train <skillret_dir> <model_dir> <cache_dir> <out_json>          2,000 train queries
  python compare.py short <skillret_dir> <model_dir> <cache_dir> <short_set> <out_json>   short EN/TR set
  python compare.py gate <catalog_json> <model_dir> <cache_dir> <gate_prompts> <out_json>  gate prompts, top-3
Skill text: BM25F fields name (x3) + description; e5 "passage: <name>: <description>"; queries "query: <text>".
Hybrid: reciprocal rank fusion, score = sum 1 / (60 + rank) over the BM25F and e5 top-100 (constant 60, untuned).
Metrics per query: recall@k (share of relevant skills in the top k), MRR (first relevant, top 100).
Paired differences: bootstrap over queries (10,000 resamples, seed 20261228), 95 % percentile interval.
Latency: per query, one at a time, on this machine (BM25F scoring; e5 encode + dot product; hybrid = both + fusion).
"""
import json
import random
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from route_my_skills.bm25f import BM25F  # noqa: E402
from route_my_skills.text import tokens  # noqa: E402

SEED = 20261228
TOP = 100
KS = (1, 3, 5)


def read_jsonl(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def rrf(*rankings, k=60):
    s = {}
    for r in rankings:
        for i, d in enumerate(r):
            s[d] = s.get(d, 0.0) + 1.0 / (k + i + 1)
    return [d for d, _ in sorted(s.items(), key=lambda kv: (-kv[1], kv[0]))]


def per_query(ranked, relevant):
    m = {f"recall@{k}": len(set(ranked[:k]) & relevant) / len(relevant) for k in KS}
    m["mrr"] = next((1.0 / (i + 1) for i, d in enumerate(ranked[:TOP]) if d in relevant), 0.0)
    return m


def bootstrap(a, b, n=10000, seed=SEED):
    a, b = np.asarray(a), np.asarray(b)
    d = a - b
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(d), size=(n, len(d)))
    means = d[idx].mean(1)
    return float(d.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


class Router:
    def __init__(self, skills, e5, cache):
        self.ids = [s["id"] for s in skills]
        self.bm = BM25F(k1=1.2)  # the default when this experiment ran
        for s in skills:
            self.bm.add({"name": tokens(s["name"].replace("-", " ")), "description": tokens(s.get("description") or "")})
        cache = Path(cache)
        if cache.exists():
            self.emb = np.load(cache)
        else:
            self.emb = e5.encode([f"passage: {s['name']}: {s.get('description') or ''}" for s in skills])
            np.save(cache, self.emb)
        self.e5 = e5

    def run(self, text):
        t0 = time.perf_counter()
        bm = [d for d, _ in self.bm.top(tokens(text), TOP)]
        t1 = time.perf_counter()
        q = self.e5.encode([f"query: {text}"])[0]
        sc = self.emb @ q
        em = list(np.argsort(-sc)[:TOP])
        t2 = time.perf_counter()
        hy = rrf(bm, em)[:TOP]
        t3 = time.perf_counter()
        lat = {"bm25f": t1 - t0, "e5": t2 - t1, "hybrid": (t1 - t0) + (t2 - t1) + (t3 - t2)}
        return {"bm25f": bm, "e5": em, "hybrid": hy}, lat


def evaluate(router, items):
    """items: [(text, set of relevant doc indices)]. Returns per-method per-query metrics and latencies."""
    per = {m: [] for m in ("bm25f", "e5", "hybrid")}
    lat = {m: [] for m in per}
    for text, rel in items:
        ranked, l = router.run(text)
        for m in per:
            per[m].append(per_query(ranked[m], rel))
            lat[m].append(l[m] * 1000)
    return per, lat


def summarise(per, lat):
    out = {"n": len(per["bm25f"]), "methods": {}, "paired_differences_95ci": {}}
    for m in per:
        out["methods"][m] = {k: round(100 * float(np.mean([p[k] for p in per[m]])), 2) for k in per[m][0]}
        out["methods"][m]["latency_ms_p50"] = round(float(np.percentile(lat[m], 50)), 2)
        out["methods"][m]["latency_ms_p95"] = round(float(np.percentile(lat[m], 95)), 2)
    for a, b in (("hybrid", "bm25f"), ("e5", "bm25f"), ("hybrid", "e5")):
        out["paired_differences_95ci"][f"{a}-{b}"] = {
            k: [round(100 * x, 2) for x in bootstrap([p[k] for p in per[a]], [p[k] for p in per[b]])] for k in per[a][0]}
    return out


def main():
    mode = sys.argv[1]
    from e5 import E5
    e5 = E5(sys.argv[3])
    cache = Path(sys.argv[4])
    cache.mkdir(parents=True, exist_ok=True)
    if mode in ("train", "short"):
        root = Path(sys.argv[2]) / "data"
        skills = read_jsonl(root / "skills" / "train.jsonl")
        pos = {s["id"]: i for i, s in enumerate(skills)}
        rel = {}
        for r in read_jsonl(root / "qrels" / "train.jsonl"):
            if r["skill_id"] in pos and r.get("relevance", 1) > 0:
                rel.setdefault(r["query_id"], set()).add(pos[r["skill_id"]])
        router = Router(skills, e5, cache / "train_passages.npy")
        if mode == "train":
            queries = [q for q in read_jsonl(root / "queries" / "train.jsonl") if q["id"] in rel]
            sample = random.Random(SEED).sample(queries, 2000)
            per, lat = evaluate(router, [(q["query"], rel[q["id"]]) for q in sample])
            res = {"set": "SkillRet train, 2,000 queries", "seed": SEED, "query_ids": [q["id"] for q in sample]}
            res.update(summarise(per, lat))
        else:
            short = json.load(open(sys.argv[5], encoding="utf-8"))["items"]
            res = {"set": "short synthetic EN/TR set (written by Claude)", "by_language": {}}
            for lang in ("en", "tr"):
                per, lat = evaluate(router, [(it[lang], rel[it["query_id"]]) for it in short])
                res["by_language"][lang] = summarise(per, lat)
        out = sys.argv[5] if mode == "train" else sys.argv[6]
    else:  # gate
        cat = json.load(open(sys.argv[2], encoding="utf-8"))["skills"]
        names = [s["name"] for s in cat]
        router = Router(cat, e5, cache / "gate_catalog_passages.npy")
        prompts = json.load(open(sys.argv[5], encoding="utf-8"))["prompts"]
        res = {"set": "phase 0 gate prompts (30), 3,000-skill catalog; evaluation only, no tuning", "rows": []}
        for p in prompts:
            ranked, _ = router.run(p["text"])
            row = {"id": p["id"], "lang": p["lang"], "kind": p["kind"]}
            for m, r in ranked.items():
                top3 = [names[i] for i in r[:3]]
                row[m] = {"top3": top3, "target_in_top3": p["target"] in top3,
                          "target_or_twin_in_top3": bool({p["target"], *p.get("accepted", [])} & set(top3))}
            res["rows"].append(row)
        res["summary"] = {}
        for m in ("bm25f", "e5", "hybrid"):
            for lang in ("en", "tr", "all"):
                rows = [r for r in res["rows"] if lang == "all" or r["lang"] == lang]
                res["summary"][f"{m}_{lang}"] = {
                    "n": len(rows),
                    "target_in_top3": sum(r[m]["target_in_top3"] for r in rows),
                    "target_or_twin_in_top3": sum(r[m]["target_or_twin_in_top3"] for r in rows)}
        out = sys.argv[6]
    Path(out).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k not in ("query_ids", "rows")}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
