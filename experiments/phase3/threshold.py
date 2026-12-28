"""Can a simple score threshold keep the hook silent when no skill is needed?

Usage: python threshold.py <skillret_dir> <catalog3000_json> <out_json>
Signals: top (best score), share (best score / sum of the request words' idf, unknown words at the highest idf),
per_word (best score / number of different words), lead (best score / fifth score).
Choice, only on the 1,000 SkillRet train tuning queries of phase 2: each signal gets the threshold that keeps 95 % of
the requests whose top five hold a correct skill; the signal that silences most of the same requests after their
correct skills are taken out wins. The gate prompts and the eval pool are not read.
Rule fixed before the first run: the threshold is reliable, and goes into the hook, only if it keeps at least 90 % of
the correct top fives on every report set (train_2000, short_en, short_tr; 10,123 and 3,000 skills) and silences at
least 50 % of the synthetic no-skill messages in each language and catalog.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "experiments" / "phase1"), str(ROOT / "experiments" / "phase2")]
from compare import read_jsonl  # noqa: E402
from fields import body_of  # noqa: E402
from route_my_skills.index import SkillIndex  # noqa: E402
from route_my_skills.skillmd import Skill  # noqa: E402
from route_my_skills.text import tokens  # noqa: E402

KEEP_TUNE, KEEP_REPORT, SILENCE_REPORT = 0.95, 0.90, 0.50


class Router:
    def __init__(self, skills):
        self.ids = [s["id"] for s in skills]
        self.index = SkillIndex.from_skills(Skill(name=s["name"], description=s.get("description") or "",
                                                  path=Path(str(i)), body=body_of(s)) for i, s in enumerate(skills))
        n = len(skills)
        df = {t: size // 4 for t, size in self.index.db.execute("SELECT term, length(docs) FROM terms")}
        self.idf = lambda t: math.log(1 + (n - df.get(t, 0) + 0.5) / (df.get(t, 0) + 0.5))

    def signals(self, text, without=frozenset()):
        """(signals, top five ids), as if the skills in `without` were not installed."""
        hits = [(self.ids[int(e["path"])], s) for e, s in self.index.route(text, 5 + len(without))]
        hits = [h for h in hits if h[0] not in without][:5]
        words = set(tokens(text))
        if not hits:
            return {k: 0.0 for k in ("top", "share", "per_word", "lead")}, []
        top = hits[0][1]
        return {"top": top, "share": top / sum(map(self.idf, words)), "per_word": top / len(words),
                "lead": top / hits[4][1] if len(hits) == 5 else 9.0}, [h[0] for h in hits]


def main():
    data = Path(sys.argv[1]) / "data"
    train = read_jsonl(data / "skills" / "train.jsonl")
    keep = {s["id"] for s in json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["skills"]}
    routers = {"10123": Router(train), "3000": Router([s for s in train if s["id"] in keep])}
    rel = {}
    for r in read_jsonl(data / "qrels" / "train.jsonl"):
        if r.get("relevance", 1) > 0:
            rel.setdefault(r["query_id"], set()).add(r["skill_id"])
    queries = {q["id"]: q["query"] for q in read_jsonl(data / "queries" / "train.jsonl")}
    exp = ROOT / "experiments"
    tune = json.loads((exp / "phase2" / "results" / "fields_run.json").read_text(encoding="utf-8"))["tune_query_ids"]
    report = json.loads((exp / "phase1" / "results" / "compare_train_2000.json").read_text(encoding="utf-8"))["query_ids"]
    short = json.loads((exp / "phase1" / "short_en_tr.json").read_text(encoding="utf-8"))["items"]
    quiet = json.loads((exp / "phase3" / "no_skill_messages.json").read_text(encoding="utf-8"))
    big = routers["10123"]

    good = [s for q in tune for s, top in [big.signals(queries[q])] if set(top) & rel[q]]
    bad = [big.signals(queries[q], frozenset(rel[q]))[0] for q in tune]
    res = {"tuning": {"requests": len(tune), "correct_top5": len(good), "signals": {}}, "report": {}}
    for name in good[0]:
        cut = float(np.quantile([s[name] for s in good], 1 - KEEP_TUNE))
        res["tuning"]["signals"][name] = {"threshold": round(cut, 4), "silenced_without_correct_skill_pct":
                                          round(100 * float(np.mean([s[name] < cut for s in bad])), 1)}
    sig = max(res["tuning"]["signals"], key=lambda n: res["tuning"]["signals"][n]["silenced_without_correct_skill_pct"])
    res["chosen"] = sig
    sets = {"train_2000": [(queries[q], rel[q]) for q in report], "short_en": [(i["en"], rel[i["query_id"]]) for i in short],
            "short_tr": [(i["tr"], rel[i["query_id"]]) for i in short]}
    checks = []
    for size, router in routers.items():
        installed, rows = set(router.ids), {}
        for name, items in sets.items():
            ok = [s for text, want in items if want & installed for s, top in [router.signals(text)] if set(top) & want]
            rows[name] = {"correct_top5": len(ok)}
            for n, t in res["tuning"]["signals"].items():
                rows[name][f"kept_pct_{n}"] = round(100 * float(np.mean([s[n] >= t["threshold"] for s in ok])), 1)
            checks.append(rows[name][f"kept_pct_{sig}"] >= 100 * KEEP_REPORT)
        for lang in ("en", "tr"):
            got = [router.signals(m)[0] for m in quiet[lang]]
            rows[f"no_skill_{lang}"] = {"messages": len(got), "silent_without_threshold": sum(s["top"] == 0 for s in got)}
            for n, t in res["tuning"]["signals"].items():
                rows[f"no_skill_{lang}"][f"silenced_pct_{n}"] = round(100 * float(np.mean([s[n] < t["threshold"] for s in got])), 1)
            checks.append(rows[f"no_skill_{lang}"][f"silenced_pct_{sig}"] >= 100 * SILENCE_REPORT)
        res["report"][size] = rows
    res["reliable"] = all(checks)
    Path(sys.argv[3]).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
