"""Phase 0 diagnostic: are the project's skills in the listing under each isolation mode?

Usage: python -I run_diag.py <work_dir> <out_dir> <variant> [--dry-run]
variant: a = --restricted, b = --setting-sources project. One `claude -p` call per invocation, no retries.
Records the listed skills, plugins, hooks and the debug-log lines about skill loading and the listing budget.
"""
import json, re, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir
from harness import clean_env, command  # noqa: E402

PROMPT = "Reply with the single word OK."
VARIANTS = {"a": "restricted", "b": "setting-sources"}


def summarise(jsonl, debug, work):
    evs = [json.loads(l) for l in jsonl.read_text(encoding="utf-8", errors="replace").splitlines() if l.startswith("{")]
    init = next((e for e in evs if e.get("type") == "system" and e.get("subtype") == "init"), {})
    res = next((e for e in evs if e.get("type") == "result"), {})
    catalog = {p.name for p in (work / "proj_native" / ".claude" / "skills").iterdir()}
    skills = init.get("skills") or []
    dtext = debug.read_text(encoding="utf-8", errors="replace") if debug.exists() else ""
    pick = lambda pat: [l[24:260] for l in dtext.splitlines() if re.search(pat, l, re.I)][:6]
    return {
        "model": init.get("model"), "skills_listed": len(skills),
        "catalog_skills_listed": sum(1 for s in skills if s in catalog),
        "other_skills": [s for s in skills if s not in catalog],
        "plugins": init.get("plugins"), "mcp_servers": init.get("mcp_servers"),
        "loaded_line": pick(r"Loaded \d+ unique skills|getSkills returning|Sending \d+ skills"),
        "budget_lines": pick(r"budget|truncat|descriptions? (dropped|omitted|removed)"),
        "hook_lines": pick(r"Hooks: |hook.*(registered|loaded from)"),
        "cost_usd": res.get("total_cost_usd"), "usage": res.get("usage"), "result": str(res.get("result", ""))[:80],
    }


def main():
    work, out, variant = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), sys.argv[3]
    out.mkdir(parents=True, exist_ok=True)
    stem = out / f"diag_{variant}"
    cmd = command(work / "harness" / "settings_A.json", stem.with_suffix(".debug.log"), VARIANTS[variant])
    if "--dry-run" in sys.argv:
        print(" ".join(cmd[1:]))
        return
    t = time.perf_counter()
    r = subprocess.run(cmd, cwd=work / "proj_native", input=PROMPT.encode("utf-8"), capture_output=True,
                       env=clean_env(), timeout=300)
    stem.with_suffix(".jsonl").write_bytes(r.stdout)
    stem.with_suffix(".stderr.txt").write_bytes(r.stderr)
    s = summarise(stem.with_suffix(".jsonl"), stem.with_suffix(".debug.log"), work)
    s.update(variant=variant, rc=r.returncode, seconds=round(time.perf_counter() - t))
    (stem.with_suffix(".summary.json")).write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(s, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
