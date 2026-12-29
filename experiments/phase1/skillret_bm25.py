"""Reproduce SkillRet's BM25 baseline, and score our BM25F on the same data.

Usage: python skillret_bm25.py <skills_jsonl> <queries_jsonl> <qrels_jsonl> <method> [<out_json>]
method: "paper" -> bm25s, default k1/b, stopwords="en", document "name | description | skill_md"
                   (as in ThakiCloud/SKILLRET skillret/eval.py, eval_bm25)
        "bm25f" -> route_my_skills BM25F with its default fields (name, description, when_to_use), no body
Metrics as in pytrec_eval with binary relevance, averaged over queries: ndcg_cut@k, recall@k, and
completeness@k (share of queries with recall@k = 1), for k = 5, 10, 15.
Run once per method, untuned. The SkillRet eval pool is used only for this reproduction (user decision).
"""
import json
import math
import sys
import time
from pathlib import Path

KS = (5, 10, 15)


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def metrics(ranked, relevant):
    out = {}
    for k in KS:
        top = ranked[:k]
        hits = [1 if d in relevant else 0 for d in top]
        dcg = sum(h / math.log2(i + 2) for i, h in enumerate(hits))
        idcg = sum(1 / math.log2(i + 2) for i in range(min(len(relevant), k)))
        rec = sum(hits) / len(relevant)
        out[f"ndcg@{k}"] = dcg / idcg
        out[f"recall@{k}"] = rec
        out[f"completeness@{k}"] = 1.0 if rec == 1.0 else 0.0
    return out


def run_paper(skills, queries, k):
    import bm25s

    texts = []
    for s in skills:
        name, desc, body = (s.get("name") or "").strip(), (s.get("description") or "").strip(), (s.get("skill_md") or "").strip()
        texts.append(f"{name} | {desc} | {body or desc}")
    retriever = bm25s.BM25()
    retriever.index(bm25s.tokenize(texts, stopwords="en", show_progress=False), show_progress=False)
    q_tok = bm25s.tokenize([q["query"] or "NONE" for q in queries], stopwords="en", show_progress=False)
    docs, _ = retriever.retrieve(q_tok, k=k, show_progress=False)
    return [[skills[i]["id"] for i in row] for row in docs]


def run_bm25f(skills, queries, k):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
    from route_my_skills.bm25f import BM25F
    from route_my_skills.text import tokens

    m = BM25F(k1=1.2)  # the default when this experiment ran
    for s in skills:
        m.add({"name": tokens(s["name"].replace("-", " ")), "description": tokens(s.get("description") or "")})
    return [[skills[d]["id"] for d, _ in m.top(tokens(q["query"]), k)] for q in queries]


def main():
    skills, queries, qrels = (read_jsonl(p) for p in sys.argv[1:4])
    method = sys.argv[4]
    rel = {}
    for r in qrels:
        if r.get("relevance", 1) > 0:
            rel.setdefault(r["query_id"], set()).add(r["skill_id"])
    queries = [q for q in queries if q["id"] in rel]
    t = time.perf_counter()
    ranked = {"paper": run_paper, "bm25f": run_bm25f}[method](skills, queries, max(KS))
    secs = time.perf_counter() - t
    per = [metrics(r, rel[q["id"]]) for r, q in zip(ranked, queries)]
    res = {"method": method, "skills": len(skills), "queries": len(queries), "seconds": round(secs, 2)}
    res.update({m: round(100 * sum(p[m] for p in per) / len(per), 2) for m in per[0]})
    print(json.dumps(res, indent=1))
    if len(sys.argv) > 5:
        Path(sys.argv[5]).write_text(json.dumps(res, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
