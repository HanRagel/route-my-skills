"""Check the shipped router against the phase 2 experiment, and measure its speed. No setting is chosen here.

Usage: python check_router.py <skillret_dir> <gate_catalog_json> <out_json>
Quality: the 2,000 phase 1 train requests and the short EN/TR set over the 10,123 train skills, through SkillIndex
saved to disk and loaded again. The gate prompts go through the same class; they were scored before, so this only
checks that the shipped code gives the same ranks as the experiment. Latency: one request at a time, index open.
"""
import json
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "experiments" / "phase1"), str(ROOT / "experiments" / "phase2")]
from compare import read_jsonl  # noqa: E402
from fields import KS, body_of  # noqa: E402
from route_my_skills.index import SkillIndex  # noqa: E402
from route_my_skills.skillmd import Skill  # noqa: E402


def reopened(skills, folder, name):
    """Build, save and load an index. The path field carries the skill's position."""
    t = time.perf_counter()
    built = SkillIndex.from_skills(Skill(name=s["name"], description=s.get("description") or "", path=Path(str(i)),
                                         body=body_of(s)) for i, s in enumerate(skills))
    path = Path(folder) / name
    built.save(path)
    built.close()
    return SkillIndex.load(path), {"build_and_save_seconds": round(time.perf_counter() - t, 1),
                                   "index_mb": round(path.stat().st_size / 1e6, 1)}


def main():
    data, phase1, gate = Path(sys.argv[1]) / "data", ROOT / "experiments" / "phase1", ROOT / "experiments"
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
    res = {}
    with tempfile.TemporaryDirectory() as tmp:
        idx, res["index"] = reopened(skills, tmp, "train.db")
        for name, items in sets.items():
            got, ms = [], []
            for text, want in items:
                t = time.perf_counter()
                hits = idx.route(text, 20)
                ms.append(1000 * (time.perf_counter() - t))
                ranked = [int(e["path"]) for e, _ in hits]
                got.append([len(set(ranked[:k]) & want) / len(want) for k in KS])
            res[name] = {f"recall@{k}": round(100 * float(v), 2) for k, v in zip(KS, np.mean(got, axis=0))}
            res[name].update({f"latency_ms_p{q}": round(float(np.percentile(ms, q)), 1) for q in (50, 95)})
        idx.close()
        catalog = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["skills"]
        idx, _ = reopened(catalog, tmp, "gate.db")
        prompts = json.loads((gate / "phase0" / "gate_prompts.json").read_text(encoding="utf-8"))["prompts"]
        final = json.loads((gate / "phase2" / "results" / "gate_final.json").read_text(encoding="utf-8"))["rows"]
        want = {r["id"]: r["target_rank"] for r in final if r["method"] == "body_once"}
        same = 0
        for p in prompts:
            names = [e["name"] for e, _ in idx.route(p["text"], 100)]
            same += (names.index(p["target"]) + 1 if p["target"] in names else None) == want[p["id"]]
        res["gate_target_ranks_equal_to_experiment"] = f"{same}/{len(prompts)}"
        idx.close()
    Path(sys.argv[3]).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
