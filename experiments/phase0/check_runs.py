"""Per-call checks for phase 0 runs.

Usage: python -I check_runs.py <work_dir> <prompts_json> <out_dir> <summary_out_json>
For every run: is the catalog listed as expected (A, B: the whole catalog; C: none), any leak (personal skills,
non-built-in plugins, MCP servers, unknown skills), was the hook output parsed (debug log), how the skill
was loaded (Skill tool or Read, and from where), permission denials, and success.
Success: the target, or one of the prompt's pre-registered "accepted" twins, was loaded without error.
"""
import json, re, sys
from pathlib import Path

BUILTIN_SKILLS = {"design-sync", "dataviz", "update-config", "verify", "debug", "code-review", "simplify", "batch",
                  "fewer-permission-prompts", "doctor", "claude-approvals", "loop", "schedule", "eval-builder",
                  "claude-api", "run", "run-skill-generator", "plugin-authoring"}


def events(path):
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("{"):
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                pass


def main():
    work, data, out = Path(sys.argv[1]), json.load(open(sys.argv[2], encoding="utf-8")), Path(sys.argv[3])
    catalog = {p.name for p in (work / "proj_native" / ".claude" / "skills").iterdir()}
    prompts = {p["id"]: p for p in data.get("prompts", []) + ([data["perm_trial"]] if "perm_trial" in data else [])}
    rows = []
    for jl in sorted(out.glob("*.jsonl")):
        pid, cond = jl.stem.split("_", 1)
        p = prompts[pid]
        evs = list(events(jl))
        init = next((e for e in evs if e.get("type") == "system" and e.get("subtype") == "init"), {})
        res = next((e for e in evs if e.get("type") == "result"), {})
        dbg = jl.with_suffix(".debug.log")
        dtext = dbg.read_text(encoding="utf-8", errors="replace") if dbg.exists() else ""
        listed = init.get("skills") or []
        loads, denied_reads = [], []
        results = {}
        for e in evs:
            content = e.get("message", {}).get("content", []) if isinstance(e.get("message"), dict) else []
            for b in content if isinstance(content, list) else []:
                if b.get("type") == "tool_result":
                    results[b.get("tool_use_id")] = (bool(b.get("is_error")), str(b.get("content"))[:160])
        for e in evs:
            if e.get("type") != "assistant":
                continue
            for b in e["message"].get("content", []):
                if b.get("type") != "tool_use":
                    continue
                inp = b.get("input", {})
                if b["name"] == "Skill":
                    loads.append({"via": "Skill", "skill": str(inp.get("skill") or inp.get("command")), "id": b["id"]})
                elif b["name"] == "Read" and str(inp.get("file_path", "")).replace("\\", "/").lower().endswith("/skill.md"):
                    fp = str(inp["file_path"]).replace("\\", "/")
                    where = "library" if "/library/" in fp.lower() else ("project-skills" if "/.claude/skills/" in fp else "other")
                    loads.append({"via": "Read", "skill": fp.split("/")[-2], "where": where, "id": b["id"]})
        for l in loads:
            err, txt = results.get(l.pop("id"), (None, ""))
            l["error"] = err
            if err:
                l["error_text"] = txt
        m = re.search(r"Loaded (\d+) unique skills.*?user: (\d+), project: (\d+)", dtext)
        ok_loads = [l for l in loads if not l["error"]]
        good = {p["target"], *p.get("accepted", [])}
        hit = [l["skill"].split(":")[-1] for l in ok_loads if l["skill"].split(":")[-1] in good]
        rows.append({
            "id": pid, "cond": cond, "target": p["target"], "kind": p.get("kind"), "lang": p.get("lang"),
            "success": bool(hit), "loaded_target": p["target"] in hit, "loaded_accepted_twin": [s for s in hit if s != p["target"]],
            "loaded_other": [l["skill"] for l in ok_loads if l["skill"].split(":")[-1] not in good],
            "loads": loads,
            "catalog_listed": sum(1 for s in listed if s in catalog),
            "listing_as_expected": (sum(1 for s in listed if s in catalog) == len(catalog)) if cond in ("A", "B") else (sum(1 for s in listed if s in catalog) == 0),
            "leak_unknown_skills": [s for s in listed if s not in catalog and s not in BUILTIN_SKILLS],
            "leak_user_skills": int(m.group(2)) if m else None,
            "leak_plugins": [x.get("source") for x in (init.get("plugins") or []) if not str(x.get("source", "")).endswith("@builtin")],
            "leak_mcp": init.get("mcp_servers") or [],
            "hook_expected": cond != "A",
            "hook_parsed": bool(re.search(r"Hook UserPromptSubmit .*success", dtext)) and "route-my-skills: skills matching" in dtext,
            "permission_denials": [str(d)[:160] for d in (res.get("permission_denials") or [])],
            "model": init.get("model"), "num_turns": res.get("num_turns"), "cost_usd": res.get("total_cost_usd"),
            "output_tokens": (res.get("usage") or {}).get("output_tokens"), "is_error": res.get("is_error"),
        })
    json.dump(rows, open(sys.argv[4], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for r in rows:
        print(json.dumps({k: r[k] for k in ("id", "cond", "kind", "success", "loaded_accepted_twin", "loaded_other", "loads", "catalog_listed", "listing_as_expected", "leak_unknown_skills", "leak_user_skills", "leak_plugins", "leak_mcp", "hook_expected", "hook_parsed", "permission_denials", "num_turns", "cost_usd")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
