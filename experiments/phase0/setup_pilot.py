"""Build the phase 0 test projects, the oracle hook and its settings files.

Usage: python -I setup_pilot.py <catalog_json> <prompts_json or -> <work_dir> [--library-outside]

Creates, inside <work_dir> (which must be outside any other git repository):
  proj_native/.claude/skills/<name>/SKILL.md     conditions A and B (native listing); own git repo
  proj_library/rms-library/<name>/SKILL.md       condition C (outside Claude Code's skill folders); own git repo
  or, with --library-outside, library/<name>/SKILL.md outside both projects, as in a real install.
  In that case every settings file (A, B and C alike, so permissions stay equal) carries one narrow rule,
  permissions.allow = Read(//<drive>/<path>/library/**); settings_C_norule.json omits it, for the permission trial.
  harness/oracle_hook.py, harness/oracle_B.json, harness/oracle_C.json
  harness/settings_A.json, settings_B.json, settings_C.json
Each project is committed so that its git status is clean. The library sits inside the C project, so all
three conditions run with the same tools, permissions and flags; only the project and the hook differ.
"""
import json, math, os, re, shutil, stat, subprocess, sys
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
    data = {} if sys.argv[2] == "-" else json.load(open(sys.argv[2], encoding="utf-8"))
    prompts = data.get("prompts", []) + ([data["perm_trial"]] if "perm_trial" in data else [])
    work = Path(sys.argv[3]).resolve()
    if work.exists():
        # git object files are read-only on Windows; clear the flag and retry
        shutil.rmtree(work, onerror=lambda fn, path, _: (os.chmod(path, stat.S_IWRITE), fn(path)))
    outside = "--library-outside" in sys.argv
    library = work / "library" if outside else work / "proj_library" / "rms-library"
    hook_dir = work / "harness"
    by_name = {s["name"]: s for s in catalog}
    for p in prompts:
        assert p["target"] in by_name, p["target"]
    for root in (work / "proj_native" / ".claude" / "skills", library):
        for s in catalog:
            d = root / s["name"]
            d.mkdir(parents=True)
            text = skill_md(s)
            assert "!`" not in text, s["name"]
            (d / "SKILL.md").write_text(text, encoding="utf-8")
    (work / "proj_library").mkdir(parents=True, exist_ok=True)
    (work / "proj_library" / "README.md").write_text("Test project for condition C.\n", encoding="utf-8")
    for proj in ("proj_native", "proj_library"):
        git = ["git", "-C", str(work / proj), "-c", "user.name=rms-test", "-c", "user.email=rms-test@example.invalid"]
        subprocess.run(["git", "init", "-q", str(work / proj)], check=True)
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-q", "-m", "test fixture"], check=True)
    hook_dir.mkdir()
    (hook_dir / "oracle_hook.py").write_text(HOOK, encoding="utf-8")

    oracle_b, oracle_c, plan = {}, {}, []
    for p in prompts:
        names = [p["target"]] + neighbours(catalog, p["target"])
        lines_b = [f"- {n}: {short(by_name[n]['description'])}" for n in names]
        lines_c = [f"- {n}: {short(by_name[n]['description'])} ({library / n / 'SKILL.md'})" for n in names]
        head = "route-my-skills: skills matching this message —"
        oracle_b[p["text"]] = "\n".join([head] + lines_b)
        oracle_c[p["text"]] = "\n".join([head] + lines_c)
        plan.append({"id": p["id"], "suggested": names})
    json.dump(oracle_b, open(hook_dir / "oracle_B.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(oracle_c, open(hook_dir / "oracle_C.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    posix = "//" + library.drive[0].lower() + library.as_posix()[2:] if library.drive else "/" + library.as_posix()
    rule = {"permissions": {"allow": [f"Read({posix}/**)"]}} if outside else {}

    def settings(table=None, with_rule=True):
        s = dict(rule) if with_rule else {}
        if table:
            cmd = {"type": "command", "command": "python",
                   "args": ["-I", str(hook_dir / "oracle_hook.py"), str(hook_dir / table)], "timeout": 10}
            s["hooks"] = {"UserPromptSubmit": [{"hooks": [cmd]}]}
        return s

    json.dump(settings(), open(hook_dir / "settings_A.json", "w"), indent=1)
    json.dump(settings("oracle_B.json"), open(hook_dir / "settings_B.json", "w"), indent=1)
    json.dump(settings("oracle_C.json"), open(hook_dir / "settings_C.json", "w"), indent=1)
    if outside:
        json.dump(settings("oracle_C.json", with_rule=False), open(hook_dir / "settings_C_norule.json", "w"), indent=1)
    json.dump(plan, open(hook_dir / "suggestions.json", "w"), indent=1)
    print(json.dumps(plan, indent=1))


if __name__ == "__main__":
    main()
