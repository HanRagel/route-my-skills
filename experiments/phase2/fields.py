"""Phase 2 retrieval experiments: more candidates, a body field, a Turkish field and a long-query rule.

Usage:
  python fields.py run  <skillret_dir> <out_json> [<translations_json>]
  python fields.py gate <catalog_json> <run_json> <out_json> [<translations_json>]

Splits, all from the SkillRet train pool: settings are chosen on 1,000 tuning queries; results are reported on the
2,000 queries of phase 1 and on the 100 short EN/TR requests. The three sets do not overlap. The eval pool is not
read. The Turkish field is not tuned: it gets the weights of the English fields. `gate` scores the 30 phase 0 gate
prompts once, with the settings that `run` chose.
Rules fixed before the first run: a setting is chosen by tuning Recall@5; a change is adopted only when the 95 %
interval of its paired Recall@5 difference from BM25F is above zero on a report set and not below zero on any other.
SkillRet queries are generated from skill bodies, so the gain of the body field is probably inflated on them.
"""
import json
import random
import re
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "experiments" / "phase1")]
from compare import bootstrap, read_jsonl  # noqa: E402
from route_my_skills.bm25f import BM25F, DEFAULT_FIELDS  # noqa: E402
from route_my_skills.text import normalise, tokens, WORD_RE  # noqa: E402

TUNE_SEED = 20261230
KS = (1, 3, 5, 10, 20)
BODY_CHARS = {"head": 2000, "full": None}
BODY_WEIGHTS = (0.05, 0.1, 0.2, 0.4)
TR_STOP = frozenset(
    "ve veya ile bir bu su o da de mi icin gibi ama cok daha en ne nasil ben sen biz siz bana benim bizim "
    "olan olarak her var yok ya ki sonra once kadar gore".split())
FENCE = re.compile(r"```.*?(```|\Z)", re.S)


def tr_tokens(text):
    """Turkish side: stop words out, then the first five letters, a common light stemmer for Turkish."""
    return ["tr:" + w[:5] for w in WORD_RE.findall(normalise(text)) if w not in TR_STOP]


def denoise(text):
    """Drop pasted code and data: fenced blocks, and lines in which under 60 % of the characters are letters or
    spaces. Only for requests over 60 words; the text is kept if fewer than 8 words would remain."""
    if len(text.split()) <= 60:
        return text
    lines = FENCE.sub("\n", text).splitlines()
    kept = "\n".join(l for l in lines if l.strip() and sum(c.isalpha() or c == " " for c in l) >= 0.6 * len(l))
    return kept if len(kept.split()) >= 8 else text


def body_of(skill):
    if "body" in skill:
        return skill["body"]
    md = skill.get("skill_md") or ""
    end = md.find("\n---", 3) if md.startswith("---") else -1
    return md[end + 4:] if end != -1 else md


def build(skills, body=None, body_weight=0.0, translations=None):
    fields = {f: DEFAULT_FIELDS[f] for f in ("name", "description")}
    if body:
        fields["body"] = (body_weight, 0.75)
    if translations is not None:
        fields.update(name_tr=DEFAULT_FIELDS["name"], description_tr=DEFAULT_FIELDS["description"])
    m = BM25F(fields, k1=1.2)  # the default when this experiment ran
    for s in skills:
        doc = {"name": tokens(s["name"].replace("-", " ")), "description": tokens(s.get("description") or "")}
        if body:
            doc["body"] = tokens(body_of(s)[:BODY_CHARS[body]])
        if translations is not None:
            t = translations.get(s.get("id", s["name"])) or {}
            doc.update(name_tr=tr_tokens(t.get("name", "")), description_tr=tr_tokens(t.get("description", "")))
        m.add(doc)
    return m


def query_tokens(text, clean="none", turkish=False):
    """clean: none, strip (denoise), once (each word counts once) or both."""
    text = denoise(text) if clean in ("strip", "both") else text
    en, tr = tokens(text), tr_tokens(text) if turkish else []
    return list(dict.fromkeys(en)) + list(dict.fromkeys(tr)) if clean in ("once", "both") else en + tr


def evaluate(model, items, clean="none", turkish=False):
    per, ms = [], []
    for text, rel in items:
        t = time.perf_counter()
        ranked = [d for d, _ in model.top(query_tokens(text, clean, turkish), 100)]
        ms.append(1000 * (time.perf_counter() - t))
        row = {f"recall@{k}": len(set(ranked[:k]) & rel) / len(rel) for k in KS}
        row["mrr"] = next((1 / (i + 1) for i, d in enumerate(ranked) if d in rel), 0.0)
        per.append(row)
    return per, ms


def summary(per, ms, base=None):
    out = {k: round(100 * float(np.mean([p[k] for p in per])), 2) for k in per[0]}
    out["latency_ms_p50"], out["latency_ms_p95"] = (round(float(np.percentile(ms, q)), 1) for q in (50, 95))
    if base is not None:
        out["diff_vs_bm25f_95ci"] = {k: [round(100 * x, 2) for x in bootstrap([p[k] for p in per], [p[k] for p in base])]
                                     for k in per[0]}
    return out


def listing_tokens(skills, k, width=80, samples=2000):
    """Mean size of k one-line candidates, `- name: description cut to width`, estimated as characters / 4."""
    size = [len(s["name"]) + 5 + min(width, len(s.get("description") or "")) for s in skills]
    return round(k * float(np.mean(random.Random(0).sample(size, min(samples, len(size))))) / 4)


def adopted(reports):
    """Apply the fixed rule to {set: [diff, low, high]}."""
    return any(r[1] > 0 for r in reports.values()) and not any(r[2] < 0 for r in reports.values())


def cmd_run(root, out, tr_path=None):
    data = Path(root) / "data"
    skills = read_jsonl(data / "skills" / "train.jsonl")
    pos = {s["id"]: i for i, s in enumerate(skills)}
    rel = {}
    for r in read_jsonl(data / "qrels" / "train.jsonl"):
        if r["skill_id"] in pos and r.get("relevance", 1) > 0:
            rel.setdefault(r["query_id"], set()).add(pos[r["skill_id"]])
    queries = {q["id"]: q["query"] for q in read_jsonl(data / "queries" / "train.jsonl") if q["id"] in rel}
    phase1 = ROOT / "experiments" / "phase1"
    report_ids = json.loads((phase1 / "results" / "compare_train_2000.json").read_text(encoding="utf-8"))["query_ids"]
    short = json.loads((phase1 / "short_en_tr.json").read_text(encoding="utf-8"))["items"]
    used = set(report_ids) | {it["query_id"] for it in short}
    tune_ids = random.Random(TUNE_SEED).sample([q for q in queries if q not in used], 1000)
    tune = [(queries[q], rel[q]) for q in tune_ids]
    sets = {"train_2000": [(queries[q], rel[q]) for q in report_ids],
            "short_en": [(it["en"], rel[it["query_id"]]) for it in short],
            "short_tr": [(it["tr"], rel[it["query_id"]]) for it in short]}
    res = {"tune_seed": TUNE_SEED, "tune_query_ids": tune_ids, "tuning": {}, "chosen": {}, "report": {},
           "listing_tokens_estimate": {k: listing_tokens(skills, k) for k in (3, 5, 10, 20)}}

    def r5(per):
        return round(100 * float(np.mean([p["recall@5"] for p in per])), 2)

    base = build(skills)
    for clean in ("none", "strip", "once", "both"):
        res["tuning"][f"query:{clean}"] = r5(evaluate(base, tune, clean)[0])
    clean = max(("strip", "once", "both"), key=lambda c: res["tuning"][f"query:{c}"])
    for body in BODY_CHARS:
        m = build(skills, body, 1.0)
        for w in BODY_WEIGHTS:
            m.fields["body"] = (w, 0.75)
            res["tuning"][f"body:{body}:{w}"] = r5(evaluate(m, tune)[0])
    key = max((k for k in res["tuning"] if k.startswith("body")), key=lambda k: res["tuning"][k])
    body, weight = key.split(":")[1], float(key.split(":")[2])
    res["chosen"] = {"clean": clean, "body": body, "body_weight": weight}

    translations = json.loads(Path(tr_path).read_text(encoding="utf-8")) if tr_path else None
    baseline = {n: evaluate(base, items) for n, items in sets.items()}
    res["report"]["bm25f"] = {n: summary(*r) for n, r in baseline.items()}
    variants = {"clean": (base, clean, False), "body": (build(skills, body, weight), "none", False)}
    if translations is not None:
        variants["turkish"] = (build(skills, translations=translations), "none", True)
    keep = {}
    for name, (m, c, turkish) in variants.items():
        rows = {n: summary(*evaluate(m, items, c, turkish), baseline[n][0]) for n, items in sets.items()}
        res["report"][name] = rows
        keep[name] = adopted({n: r["diff_vs_bm25f_95ci"]["recall@5"] for n, r in rows.items()})
    res["adopted"] = keep
    if sum(keep.values()) > 1:
        m = build(skills, body if keep["body"] else None, weight, translations if keep.get("turkish") else None)
        res["report"]["combined"] = {
            n: summary(*evaluate(m, items, clean if keep["clean"] else "none", keep.get("turkish", False)), baseline[n][0])
            for n, items in sets.items()}
    Path(out).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "tune_query_ids"}, indent=1))


def cmd_gate(catalog, run, out, tr_path=None):
    skills = json.loads(Path(catalog).read_text(encoding="utf-8"))["skills"]
    prompts = json.loads((ROOT / "experiments" / "phase0" / "gate_prompts.json").read_text(encoding="utf-8"))["prompts"]
    r = json.loads(Path(run).read_text(encoding="utf-8"))
    keep, ch = r["adopted"], r["chosen"]
    turkish = keep.get("turkish", False)
    translations = json.loads(Path(tr_path).read_text(encoding="utf-8")) if turkish else None
    models = {"bm25f": (build(skills), "none", False),
              "adopted": (build(skills, ch["body"] if keep["body"] else None, ch["body_weight"], translations),
                          ch["clean"] if keep["clean"] else "none", turkish)}
    res = {"adopted": keep, "summary": {}, "rows": []}
    for name, (m, clean, tr) in models.items():
        for p in prompts:
            ranked = [skills[d]["name"] for d, _ in m.top(query_tokens(p["text"], clean, tr), 100)]
            ok = {p["target"], *p["accepted"]}
            res["rows"].append({"id": p["id"], "lang": p["lang"], "method": name,
                                "target_rank": ranked.index(p["target"]) + 1 if p["target"] in ranked else None,
                                "target_or_twin_rank": next((i + 1 for i, n in enumerate(ranked) if n in ok), None)})
        for lang in ("en", "tr"):
            rows = [x for x in res["rows"] if x["method"] == name and x["lang"] == lang]
            res["summary"][f"{name}_{lang}"] = {"n": len(rows), **{
                f"{key}_top{k}": sum((x[f"{key}_rank"] or 999) <= k for x in rows)
                for key in ("target", "target_or_twin") for k in (3, 10, 20)}}
    Path(out).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res["summary"], indent=1))


if __name__ == "__main__":
    {"run": cmd_run, "gate": cmd_gate}[sys.argv[1]](*sys.argv[2:])
