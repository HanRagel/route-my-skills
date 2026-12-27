"""Check that no prompt contains its target's name or any three-word sequence from its description.

Usage: python -I check_prompts.py <catalog_json> <prompts_json> [<other_prompts_json> ...]
Also checks that targets are in the catalog and unique, and that no prompt id or text is shared with the
other prompt files given (e.g. the pilots). Exits 1 on any failure.
If prompts carry "kind" (normal / hard) and "accepted", it also checks, with similarity.py, that each kind
matches its threshold, that every accepted twin is in the catalog with cosine >= HARD_MIN to the target and
is not named in the prompt, and that each kind is balanced by language (difference of at most one).
"""
import json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def words(text):
    return re.findall(r"\w+", text.casefold())


def ngrams(ws, n):
    return {tuple(ws[i:i + n]) for i in range(len(ws) - n + 1)}


def main():
    catalog = {s["name"]: s for s in json.load(open(sys.argv[1], encoding="utf-8"))["skills"]}
    prompts = json.load(open(sys.argv[2], encoding="utf-8"))["prompts"]
    others = []
    for f in sys.argv[3:]:
        d = json.load(open(f, encoding="utf-8"))
        others += d.get("prompts", []) + ([d["perm_trial"]] if "perm_trial" in d else [])
    fails = []
    targets = [p["target"] for p in prompts]
    if len(set(targets)) != len(targets):
        fails.append("duplicate targets")
    other_targets, other_texts = {o["target"] for o in others}, {o["text"] for o in others}
    for p in prompts:
        t = p["target"]
        if t not in catalog:
            fails.append(f"{p['id']}: target {t} not in catalog")
            continue
        pw = words(p["text"])
        name_ws = words(t.replace("-", " "))
        if t.casefold() in p["text"].casefold() or (len(name_ws) > 1 and tuple(name_ws) in ngrams(pw, len(name_ws))):
            fails.append(f"{p['id']}: contains the skill name")
        shared = ngrams(pw, 3) & ngrams(words(catalog[t]["description"]), 3)
        if shared:
            fails.append(f"{p['id']}: shares description 3-grams {sorted(shared)[:3]}")
        if t in other_targets or p["text"] in other_texts:
            fails.append(f"{p['id']}: target or text also used in a pilot")
    if any("kind" in p for p in prompts):
        import similarity
        nn = similarity.nearest(list(catalog.values()), k=10, only={p["target"] for p in prompts})
        for p in prompts:
            got = similarity.kind(nn[p["target"]])
            if got != p.get("kind"):
                fails.append(f"{p['id']}: kind {p.get('kind')} but similarity says {got} ({nn[p['target']][0]})")
            sims = dict(nn[p["target"]])
            pw = words(p["text"])
            for a in p.get("accepted", []):
                if a not in catalog:
                    fails.append(f"{p['id']}: accepted {a} not in catalog")
                elif sims.get(a, 0) < similarity.HARD_MIN:
                    fails.append(f"{p['id']}: accepted {a} has cosine {sims.get(a, 0)} < {similarity.HARD_MIN}")
                aw = words(a.replace("-", " "))
                if a.casefold() in p["text"].casefold() or (len(aw) > 1 and tuple(aw) in ngrams(pw, len(aw))):
                    fails.append(f"{p['id']}: contains accepted name {a}")
        for k in {p["kind"] for p in prompts}:
            per = {l: sum(1 for p in prompts if p["kind"] == k and p["lang"] == l) for l in {p["lang"] for p in prompts}}
            print(f"kind {k}: {sum(per.values())} prompts, languages {per}")
            if max(per.values()) - min(per.values()) > 1:
                fails.append(f"kind {k} not balanced by language: {per}")
    langs = {l: sum(1 for p in prompts if p["lang"] == l) for l in {p["lang"] for p in prompts}}
    print(f"{len(prompts)} prompts, languages {langs}")
    if fails:
        print("\n".join(fails))
        sys.exit(1)
    print("all checks passed")


if __name__ == "__main__":
    main()
