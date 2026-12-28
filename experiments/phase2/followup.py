"""Follow-up to fields.py, designed AFTER seeing its results, so weaker evidence than the pre-set experiments.

Usage:
  python followup.py run  <skillret_dir> <translations_json> <out_json>
  python followup.py gate <catalog_json> <translations_json> <run_json> <out_json>

fields.py showed that the Turkish field helps Turkish requests and hurts English ones. Here the Turkish field is
searched only when a request looks Turkish, on top of the adopted body field and once-per-word counting. No weight is
tuned. Rule fixed before the run: adopt it when the 95 % interval of the paired Recall@5 difference from "body + once"
on the short Turkish set is above zero. English requests that are detected as English score exactly as before.
FastBM25F precomputes every term weight and scores with numpy; `run` checks that its scores match BM25F.
"""
import json
import math
import random
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fields import KS, ROOT, TR_STOP, build, query_tokens, read_jsonl, summary  # noqa: E402
from route_my_skills.text import WORD_RE, normalise  # noqa: E402

TR_CHARS = set("çğışöüÇĞİŞÖÜ")
# English words that are also in the Turkish stop list after normalisation do not count as evidence.
TR_EVIDENCE = TR_STOP - {"o", "da", "de", "mi", "ben", "her", "once", "bin", "ya", "ki", "var", "su", "en", "cok", "bir"} | {"bir", "cok"}


def looks_turkish(text):
    """At least 15 % of the words have a Turkish letter or are common Turkish function words."""
    words = WORD_RE.findall(text)
    hits = sum(bool(TR_CHARS & set(w)) or normalise(w) in TR_EVIDENCE for w in words)
    return bool(words) and hits >= 0.15 * len(words)


class FastBM25F:
    def __init__(self, model):
        n, avg = len(model.docs), model._avg()
        self.n, self.postings = n, {}
        for t, docs in model.postings.items():
            idf = math.log(1 + (n - model.df[t] + 0.5) / (model.df[t] + 0.5))
            val = []
            for d in docs:
                tf = sum(w * model.docs[d][f].get(t, 0) / (1 - b + b * model.lengths[d][f] / avg[f])
                         for f, (w, b) in model.fields.items())
                val.append(idf * tf / (model.k1 + tf))
            self.postings[t] = (np.array(docs, dtype=np.int32), np.array(val, dtype=np.float32))

    def top(self, query_tokens, k=5):
        s = np.zeros(self.n, dtype=np.float32)
        for t in query_tokens:
            if t in self.postings:
                docs, val = self.postings[t]
                s[docs] += val
        idx = np.argpartition(-s, min(k, self.n - 1))[:k]
        return [(int(i), float(s[i])) for i in idx[np.lexsort((idx, -s[idx]))] if s[i] > 0]


def evaluate(model, items, turkish):
    """turkish: None, or the detector that decides per request."""
    per, ms = [], []
    for text, rel in items:
        t = time.perf_counter()
        ranked = [d for d, _ in model.top(query_tokens(text, "once", bool(turkish and turkish(text))), 100)]
        ms.append(1000 * (time.perf_counter() - t))
        row = {f"recall@{k}": len(set(ranked[:k]) & rel) / len(rel) for k in KS}
        row["mrr"] = next((1 / (i + 1) for i, d in enumerate(ranked) if d in rel), 0.0)
        per.append(row)
    return per, ms


def cmd_run(root, tr_path, out):
    data, phase1 = Path(root) / "data", ROOT / "experiments" / "phase1"
    skills = read_jsonl(data / "skills" / "train.jsonl")
    pos, rel = {s["id"]: i for i, s in enumerate(skills)}, {}
    for r in read_jsonl(data / "qrels" / "train.jsonl"):
        if r["skill_id"] in pos and r.get("relevance", 1) > 0:
            rel.setdefault(r["query_id"], set()).add(pos[r["skill_id"]])
    queries = {q["id"]: q["query"] for q in read_jsonl(data / "queries" / "train.jsonl")}
    ids = json.loads((phase1 / "results" / "compare_train_2000.json").read_text(encoding="utf-8"))["query_ids"]
    short = json.loads((phase1 / "short_en_tr.json").read_text(encoding="utf-8"))["items"]
    sets = {"train_2000": [(queries[q], rel[q]) for q in ids],
            "short_en": [(i["en"], rel[i["query_id"]]) for i in short],
            "short_tr": [(i["tr"], rel[i["query_id"]]) for i in short]}
    slow = build(skills, "full", 0.1, json.loads(Path(tr_path).read_text(encoding="utf-8")))
    fast = FastBM25F(slow)
    worst = 0.0
    for text, _ in random.Random(0).sample(sets["train_2000"], 20) + sets["short_tr"][:20]:
        q = query_tokens(text, "once", True)
        exact = slow.scores(q)
        worst = max([worst] + [abs(exact[d] - s) / exact[d] for d, s in fast.top(q, 100)])
    res = {"max_relative_score_error_vs_bm25f": worst, "report": {},
           "detected_as_turkish": {n: sum(looks_turkish(t) for t, _ in items) for n, items in sets.items()}}
    for n, items in sets.items():
        base = evaluate(fast, items, None)
        res["report"].setdefault("body_once", {})[n] = summary(*base)
        row = summary(*evaluate(fast, items, looks_turkish), base[0])
        row["diff_vs_body_once_95ci"] = row.pop("diff_vs_bm25f_95ci")
        res["report"].setdefault("body_once_turkish_if_detected", {})[n] = row
    res["adopt_turkish_if_detected"] = (
        res["report"]["body_once_turkish_if_detected"]["short_tr"]["diff_vs_body_once_95ci"]["recall@5"][1] > 0)
    Path(out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res))


def cmd_gate(catalog, tr_path, run, out):
    skills = json.loads(Path(catalog).read_text(encoding="utf-8"))["skills"]
    prompts = json.loads((ROOT / "experiments" / "phase0" / "gate_prompts.json").read_text(encoding="utf-8"))["prompts"]
    use_tr = json.loads(Path(run).read_text(encoding="utf-8"))["adopt_turkish_if_detected"]
    full = build(skills, "full", 0.1, json.loads(Path(tr_path).read_text(encoding="utf-8")))
    methods = {"bm25f": (FastBM25F(build(skills)), "none", False), "body_once": (FastBM25F(full), "once", False)}
    if use_tr:
        methods["body_once_turkish_if_detected"] = (methods["body_once"][0], "once", True)
    res = {"set": "phase 0 gate prompts, scored once with the final settings; no tuning", "summary": {}, "rows": []}
    for name, (m, clean, tr) in methods.items():
        for p in prompts:
            q = query_tokens(p["text"], clean, tr and looks_turkish(p["text"]))
            ranked, ok = [skills[d]["name"] for d, _ in m.top(q, 100)], {p["target"], *p["accepted"]}
            res["rows"].append({"id": p["id"], "lang": p["lang"], "method": name,
                                "target_rank": ranked.index(p["target"]) + 1 if p["target"] in ranked else None,
                                "target_or_twin_rank": next((i + 1 for i, n in enumerate(ranked) if n in ok), None)})
        for lang in ("en", "tr"):
            rows = [x for x in res["rows"] if x["method"] == name and x["lang"] == lang]
            res["summary"][f"{name}_{lang}"] = {"n": len(rows), **{
                f"{key}_top{k}": sum((x[f"{key}_rank"] or 999) <= k for x in rows)
                for key in ("target", "target_or_twin") for k in (3, 5, 10, 20)}}
    Path(out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    for k, v in res["summary"].items():
        print(k, v)


if __name__ == "__main__":
    {"run": cmd_run, "gate": cmd_gate}[sys.argv[1]](*sys.argv[2:])
