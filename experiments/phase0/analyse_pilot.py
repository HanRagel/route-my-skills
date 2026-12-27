"""Summarise pilot runs: listing contents, hook firing, budget warnings, which skills were loaded, usage.

Usage: python -I analyse_pilot.py <work_dir> <prompts_json> <out_dir>
"""
import json, re, sys
from pathlib import Path


def events(path):
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                pass


def loaded_skills(evs):
    """Skills loaded in a run: Skill tool calls by name, or Read calls on a SKILL.md."""
    out = []
    for e in evs:
        if e.get("type") != "assistant":
            continue
        for block in e.get("message", {}).get("content", []):
            if block.get("type") != "tool_use":
                continue
            inp = block.get("input", {})
            if block.get("name") == "Skill":
                out.append(("Skill", str(inp.get("skill") or inp.get("command") or inp)))
            elif block.get("name") == "Read":
                fp = str(inp.get("file_path", "")).replace("\\", "/")
                if fp.lower().endswith("/skill.md"):
                    out.append(("Read", fp.split("/")[-2]))
            else:
                out.append((block.get("name"), ""))
    return out


def main():
    work, prompts, out = Path(sys.argv[1]), json.load(open(sys.argv[2], encoding="utf-8"))["prompts"], Path(sys.argv[3])
    rows = []
    for p in prompts:
        for cond in "ABC":
            stem = out / f"{p['id']}_{cond}"
            jl = stem.with_suffix(".jsonl")
            if not jl.exists():
                continue
            evs = list(events(jl))
            init = next((e for e in evs if e.get("type") == "system" and e.get("subtype") == "init"), {})
            res = next((e for e in evs if e.get("type") == "result"), {})
            dbg = stem.with_suffix(".debug.log")
            dtext = dbg.read_text(encoding="utf-8", errors="replace") if dbg.exists() else ""
            tools = loaded_skills(evs)
            skill_loads = [n for k, n in tools if k in ("Skill", "Read")]
            usage = res.get("usage", {})
            rows.append({
                "id": p["id"], "cond": cond, "target": p["target"],
                "success": any(p["target"] == n or n.endswith(":" + p["target"]) for n in skill_loads),
                "loaded": skill_loads, "other_tools": [k for k, _ in tools if k not in ("Skill", "Read")],
                "model": init.get("model"), "n_skills_listed": len(init.get("skills", []) or []),
                "non_catalog_skills": [s for s in (init.get("skills") or []) if not (work / "library" / s).exists()][:10],
                "hook_in_debug": "UserPromptSubmit" in dtext,
                "budget_lines": [l[:200] for l in dtext.splitlines() if re.search(r"budget|truncat|descriptions? (dropped|omitted)", l, re.I)][:5],
                "num_turns": res.get("num_turns"), "cost_usd": res.get("total_cost_usd"),
                "input_tokens": usage.get("input_tokens"), "cache_creation": usage.get("cache_creation_input_tokens"),
                "cache_read": usage.get("cache_read_input_tokens"), "output_tokens": usage.get("output_tokens"),
                "is_error": res.get("is_error"), "result_head": str(res.get("result", ""))[:160],
            })
    json.dump(rows, open(out / "summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for r in rows:
        print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
