"""Build the phase 0 test projects, the oracle hook and its settings files.

Usage: python -I setup_pilot.py <catalog_json> <prompts_json> <work_dir>

Creates, inside <work_dir>:
  proj_native/.claude/skills/<name>/SKILL.md   conditions A and B (native listing)
  proj_library/                                condition C (no installed skills)
  library/<name>/SKILL.md                      condition C (outside Claude Code's skill folders)
  hook/oracle_hook.py, hook/oracle_B.json, hook/oracle_C.json
  settings_A.json, settings_B.json, settings_C.json
"""
import json, math, re, shutil, sys
from collections import Counter
from pathlib import Path

HOOK = r'''import json, sys
# Oracle hook for phase 0: the suggestion is fixed per prompt, so only adoption is measured.
table = json.load(open(sys.argv[1], encoding="utf-8"))
prompt = json.loads(sys.stdin.buffer.read().decode("utf-8")).get("prompt", "").strip()
ctx = table.get(prompt)
if ctx:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ctx}}))
'''


def tokens(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def neighbours(skills, target, k=2):
    """Nearest skills to the target by TF-IDF cosine over name + description."""
    docs = [Counter(tokens(s["name"].replace("-", " ") + " " + s["description"])) for s in skills]
    df = Counter(t for d in docs for t in d)
    n = len(docs)
    vecs = []
    for d in docs:
        v = {t: c * math.log(n / df[t]) for t, c in d.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        vecs.append({t: x / norm for t, x in v.items()})
    ti = next(i for i, s in enumerate(skills) if s["name"] == target)
    tv = vecs[ti]
    sims = sorted(((sum(tv.get(t, 0) * x for t, x in v.items()), i) for i, v in enumerate(vecs) if i != ti), reverse=True)
    return [skills[i]["name"] for _, i in sims[:k]]


def skill_md(s):
    desc = s["description"].replace('"', "'")
    return f'---\nname: {s["name"]}\ndescription: "{desc}"\n---\n\n{s["body"]}\n'


def short(desc, n=140):
    return desc if len(desc) <= n else desc[: n - 1].rstrip() + "…"


def main():
    catalog = json.load(open(sys.argv[1], encoding="utf-8"))["skills"]
    prompts = json.load(open(sys.argv[2], encoding="utf-8"))["prompts"]
    work = Path(sys.argv[3]).resolve()
    if work.exists():
        shutil.rmtree(work)
    by_name = {s["name"]: s for s in catalog}
    for p in prompts:
        assert p["target"] in by_name, p["target"]
    for root in (work / "proj_native" / ".claude" / "skills", work / "library"):
        for s in catalog:
            d = root / s["name"]
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text(skill_md(s), encoding="utf-8")
    (work / "proj_library").mkdir()
    (work / "hook").mkdir()
    (work / "hook" / "oracle_hook.py").write_text(HOOK, encoding="utf-8")

    oracle_b, oracle_c, plan = {}, {}, []
    for p in prompts:
        names = [p["target"]] + neighbours(catalog, p["target"])
        lines_b = [f"- {n}: {short(by_name[n]['description'])}" for n in names]
        lines_c = [f"- {n}: {short(by_name[n]['description'])} ({(work / 'library' / n / 'SKILL.md')})" for n in names]
        head = "route-my-skills: skills matching this message —"
        oracle_b[p["text"]] = "\n".join([head] + lines_b)
        oracle_c[p["text"]] = "\n".join([head] + lines_c)
        plan.append({"id": p["id"], "suggested": names})
    json.dump(oracle_b, open(work / "hook" / "oracle_B.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(oracle_c, open(work / "hook" / "oracle_C.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    def settings(table):
        cmd = {"type": "command", "command": "python",
               "args": ["-I", str(work / "hook" / "oracle_hook.py"), str(work / "hook" / table)], "timeout": 10}
        return {"hooks": {"UserPromptSubmit": [{"hooks": [cmd]}]}}

    json.dump({}, open(work / "settings_A.json", "w"))
    json.dump(settings("oracle_B.json"), open(work / "settings_B.json", "w"), indent=1)
    json.dump(settings("oracle_C.json"), open(work / "settings_C.json", "w"), indent=1)
    json.dump(plan, open(work / "suggestions.json", "w"), indent=1)
    print(json.dumps(plan, indent=1))


if __name__ == "__main__":
    main()
