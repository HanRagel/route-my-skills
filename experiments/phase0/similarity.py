"""Nearest-neighbour similarity used to classify gate targets as normal or hard (PLAN §5.0, Sapma 4).

Usage: python -I similarity.py <catalog_json> [<name> ...]
Similarity is TF-IDF cosine over name + description, exactly as in setup_pilot.neighbours: tokens are
[a-z0-9]+ of the lower-cased "name with hyphens as spaces" + " " + description; weight = count * ln(N / df).
Prints, per skill (or per named skill), its three nearest neighbours and their cosine.
"""
import json, math, sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from setup_pilot import tokens  # noqa: E402

HARD_MIN = 0.50    # hard target: nearest other skill has cosine >= 0.50
NORMAL_MAX = 0.30  # normal target: nearest other skill has cosine < 0.30


def vectors(skills):
    docs = [Counter(tokens(s["name"].replace("-", " ") + " " + s["description"])) for s in skills]
    df = Counter(t for d in docs for t in d)
    n = len(docs)
    vecs = []
    for d in docs:
        v = {t: c * math.log(n / df[t]) for t, c in d.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        vecs.append({t: x / norm for t, x in v.items()})
    return vecs


def nearest(skills, k=3, only=None):
    """{name: [(neighbour, cosine), ...]} for every skill, or for the names in `only`."""
    vecs = vectors(skills)
    post = defaultdict(list)
    for i, v in enumerate(vecs):
        for t, x in v.items():
            post[t].append((i, x))
    out = {}
    for i, s in enumerate(skills):
        if only is not None and s["name"] not in only:
            continue
        acc = defaultdict(float)
        for t, x in vecs[i].items():
            for j, y in post[t]:
                if j != i:
                    acc[j] += x * y
        top = sorted(acc.items(), key=lambda kv: -kv[1])[:k]
        out[s["name"]] = [(skills[j]["name"], round(c, 4)) for j, c in top]
    return out


def kind(nn):
    c = nn[0][1] if nn else 0.0
    return "hard" if c >= HARD_MIN else ("normal" if c < NORMAL_MAX else "between")


if __name__ == "__main__":
    skills = json.load(open(sys.argv[1], encoding="utf-8"))["skills"]
    res = nearest(skills, only=set(sys.argv[2:]) or None)
    for name, nn in res.items():
        print(name, kind(nn), nn)
