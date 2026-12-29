"""Second try: when should the hook stay silent? (the first try is experiments/phase3/threshold.py)

Usage: python silence.py <skillret_dir> <catalog3000_json> <out_json>

New signals, all from the current top five (idf is divided by the idf of a word that no skill has, so it is 0..1):
  rare     highest idf among the request words found in the name or description of a top-five skill
  name     the same, names only
  cover    largest share of the request's idf mass found in one top-five skill's name and description
  cohere   mean cosine similarity between the names and descriptions of the top five (idf weights)
  combined logistic regression on these four, the four signals of phase 3 and the log of the number of words
The first try failed because its thresholds, chosen on long requests, did not carry over to short ones. So each tuning
request is now used three times: whole, and as a random run of 16 and of 8 words. A signal's threshold is the highest
one that keeps 95 % of the correct top fives in each of the three lengths.
Choice, only on the 1,000 SkillRet train tuning queries of phase 2: the signal that silences most of the same requests
after their correct skills are taken out, as the mean of the three lengths. The model of `combined` is fitted there too.
Rule fixed before the first run, the same as in phase 3: the chosen signal is reliable only if it keeps at least 90 %
of the correct top fives on every report set (train_2000, short_en, short_tr; 10,123 and 3,000 skills) and silences at
least 50 % of the synthetic no-skill messages in each language and catalog. Otherwise the hook does not change.
The other signals are printed for information; a signal that was not chosen cannot be adopted from this run.
The 26 requests of phase 4 are scored once with the chosen threshold, for information only. The gate prompts and the
eval pool are not read.
"""
import json
import math
import random
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "experiments" / d) for d in ("phase1", "phase2", "phase3")] + [str(ROOT / "src")]
from compare import read_jsonl  # noqa: E402
from route_my_skills.text import tokens  # noqa: E402
from threshold import KEEP_REPORT, KEEP_TUNE, SILENCE_REPORT, Router as OldRouter  # noqa: E402

SEED = 20261229
LENGTHS = (None, 16, 8)
OLD, NEW = ("top", "share", "per_word", "lead"), ("rare", "name", "cover", "cohere")
SILENT = -1e9  # nothing was found, so the hook is silent already


class Router(OldRouter):
    def __init__(self, skills):
        super().__init__(skills)
        self.names = {s["id"]: set(tokens(s["name"].replace("-", " "))) for s in skills}
        self.short = {s["id"]: self.names[s["id"]] | set(tokens(s.get("description") or "")) for s in skills}
        self.unknown = self.idf("\0")

    def cosine(self, a, b):
        def mass(words):
            return sum(self.idf(w) ** 2 for w in words)
        both = mass(self.short[a] & self.short[b])
        return both / math.sqrt(mass(self.short[a]) * mass(self.short[b])) if both else 0.0

    def signals(self, text, without=frozenset()):
        out, top = super().signals(text, without)
        if not top:
            return dict.fromkeys(OLD + NEW, SILENT) | {"words": 0.0}, []
        words = set(tokens(text))
        idf = {w: self.idf(w) / self.unknown for w in words}
        pairs = [(a, b) for i, a in enumerate(top) for b in top[i + 1:]]
        out["rare"] = max((idf[w] for t in top for w in words & self.short[t]), default=0.0)
        out["name"] = max((idf[w] for t in top for w in words & self.names[t]), default=0.0)
        out["cover"] = max(sum(idf[w] for w in words & self.short[t]) for t in top) / sum(idf.values())
        out["cohere"] = float(np.mean([self.cosine(a, b) for a, b in pairs])) if pairs else 0.0
        out["words"] = math.log(len(words))
        return out, top


def window(text, size, rng):
    words = text.split()
    if size is None or len(words) <= size:
        return text
    start = rng.randrange(len(words) - size + 1)
    return " ".join(words[start:start + size])


class Logistic:
    COLUMNS = OLD + NEW + ("words",)

    def __init__(self, good, bad):
        good, bad = ([s for s in rows if s["top"] != SILENT] for rows in (good, bad))
        x = np.array([[s[c] for c in self.COLUMNS] for s in good + bad])
        y = np.r_[np.ones(len(good)), np.zeros(len(bad))]
        self.mean, self.std = x.mean(0), x.std(0)
        z = np.c_[(x - self.mean) / self.std, np.ones(len(x))]
        self.w = np.zeros(z.shape[1])
        for _ in range(30):  # Newton steps with a small ridge
            p = 1 / (1 + np.exp(-z @ self.w))
            hess = (z * (p * (1 - p))[:, None]).T @ z + np.eye(len(self.w))
            self.w -= np.linalg.solve(hess, z.T @ (p - y) + self.w)

    def __call__(self, s):
        if s["top"] == SILENT:
            return SILENT
        return float(np.append((np.array([s[c] for c in self.COLUMNS]) - self.mean) / self.std, 1) @ self.w)


def pct(flags):
    return round(100 * float(np.mean(flags)), 1) if len(flags) else None


def main():
    data, exp = Path(sys.argv[1]) / "data", ROOT / "experiments"

    def load(path):
        return json.loads((exp / path).read_text(encoding="utf-8"))

    train = read_jsonl(data / "skills" / "train.jsonl")
    catalog = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["skills"]
    keep = {s["id"] for s in catalog}
    routers = {"10123": Router(train), "3000": Router([s for s in train if s["id"] in keep])}
    big = routers["10123"]
    rel = {}
    for r in read_jsonl(data / "qrels" / "train.jsonl"):
        if r.get("relevance", 1) > 0:
            rel.setdefault(r["query_id"], set()).add(r["skill_id"])
    queries = {q["id"]: q["query"] for q in read_jsonl(data / "queries" / "train.jsonl")}
    tune = load("phase2/results/fields_run.json")["tune_query_ids"]
    report = load("phase1/results/compare_train_2000.json")["query_ids"]
    short = load("phase1/short_en_tr.json")["items"]
    quiet, trial = load("phase3/no_skill_messages.json"), load("phase4/quality_prompts.json")["prompts"]

    rng = random.Random(SEED)
    good, bad = {}, {}
    for size in LENGTHS:
        texts = [(q, window(queries[q], size, rng)) for q in tune]
        good[size] = [s for q, t in texts for s, top in [big.signals(t)] if set(top) & rel[q]]
        bad[size] = [big.signals(t, frozenset(rel[q]))[0] for q, t in texts]
    model = Logistic(sum(good.values(), []), sum(bad.values(), []))
    value = {n: (lambda s, n=n: s[n]) for n in OLD + NEW} | {"combined": model}

    res = {"tuning": {"requests": len(tune), "correct_top5": {str(z or "whole"): len(good[z]) for z in LENGTHS},
                      "signals": {}}, "report": {}}
    cuts = {}
    for n, f in value.items():
        cuts[n] = min(float(np.quantile([f(s) for s in good[z]], 1 - KEEP_TUNE)) for z in LENGTHS)
        gone = [pct([f(s) < cuts[n] for s in bad[z]]) for z in LENGTHS]
        res["tuning"]["signals"][n] = {"threshold": round(cuts[n], 4), "silenced_without_correct_skill_pct": gone,
                                       "mean": round(float(np.mean(gone)), 1)}
    sig = max(value, key=lambda n: res["tuning"]["signals"][n]["mean"])
    res["chosen"] = sig
    res["combined_weights"] = dict(zip(Logistic.COLUMNS + ("bias",), map(lambda v: round(float(v), 3), model.w)))

    sets = {"train_2000": [(queries[q], rel[q]) for q in report], "short_en": [(i["en"], rel[i["query_id"]]) for i in short],
            "short_tr": [(i["tr"], rel[i["query_id"]]) for i in short]}
    checks = {}
    for size, router in routers.items():
        installed, rows = set(router.ids), {}
        for name, items in sets.items():
            ok = [s for text, want in items if want & installed for s, top in [router.signals(text)] if set(top) & want]
            rows[name] = {"correct_top5": len(ok)} | {n: pct([f(s) >= cuts[n] for s in ok]) for n, f in value.items()}
            checks[f"{size} {name} kept"] = [rows[name][sig], rows[name][sig] >= 100 * KEEP_REPORT]
        for lang in ("en", "tr"):
            got = [router.signals(m)[0] for m in quiet[lang]]
            rows[f"no_skill_{lang}"] = {"messages": len(got), "silent_already": sum(s["top"] == SILENT for s in got)} | {
                n: pct([f(s) < cuts[n] for s in got]) for n, f in value.items()}
            checks[f"{size} no_skill_{lang} silenced"] = [rows[f"no_skill_{lang}"][sig],
                                                          rows[f"no_skill_{lang}"][sig] >= 100 * SILENCE_REPORT]
        res["report"][size] = rows
    res["checks"], res["reliable"] = checks, all(ok for _, ok in checks.values())

    name_of = {s["id"]: s["name"] for s in catalog}
    res["phase4_requests"] = []
    for p in trial:
        s, top = routers["3000"].signals(p["text"])
        res["phase4_requests"].append({"id": p["id"], "target_in_top5": p.get("target") in {name_of[t] for t in top},
                                       "silent": value[sig](s) < cuts[sig]})
    Path(sys.argv[3]).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
