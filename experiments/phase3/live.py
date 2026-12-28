"""Does Claude call search_skills by itself on Turkish requests, and does it open the right skill? Rule: PLAN.md, 4.12.

Usage:
  python live.py setup  <work_dir> <index_db>            project, settings and MCP config; no calls
  python live.py run    <work_dir> <out_dir> <n_calls>   the next calls of the fixed order (24 in all), no retries
  python live.py report <work_dir> <out_dir> <json>
Arms: `tool` = the real hook with --search plus the rms MCP server; `plain` = the real hook without --search and no
server. A runs in both arms, B and C only in `tool`. Raw outputs stay in <out_dir>, outside the repository.
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "experiments" / "phase0")]
from harness import clean_env, command  # noqa: E402
from route_my_skills import install  # noqa: E402

MODEL, MAX_COST, MAX_CALLS = "claude-opus-5-6", 4.0, 24
LIBRARY = "//c/rms-phase0/library"
TOOL = "mcp__rms__search_skills"
PROMPTS = json.loads(Path(__file__).with_name("live_prompts.json").read_text(encoding="utf-8"))["prompts"]


def order():
    """A in both arms, back to back, with the arm that goes first alternating; then B and C in the tool arm only."""
    out = []
    for i, p in enumerate([p for p in PROMPTS if p["kind"] == "A"]):
        arms = ["tool", "plain"] if i % 2 == 0 else ["plain", "tool"]
        out += [(p, arm) for arm in arms]
    return out + [(p, "tool") for p in PROMPTS if p["kind"] != "A"]


def setup(work, index):
    work.mkdir(parents=True)
    (work / "project").mkdir()
    subprocess.run(["git", "init", "-q", str(work / "project")], check=True)
    python = install.hook_python()
    (work / "mcp.json").write_text(json.dumps({"mcpServers": {"rms": {
        "type": "stdio", "command": python, "args": ["-I", str(install.SERVER), str(Path(index).resolve())]}}},
        indent=1), encoding="utf-8")
    for arm, search in (("tool", True), ("plain", False)):
        allow = [f"Read({LIBRARY}/**)"] + ([TOOL] if search else [])
        (work / f"settings_{arm}.json").write_text(json.dumps(
            {"permissions": {"allow": allow},
             "hooks": {"UserPromptSubmit": [{"hooks": [install.handler(index, python=python, search=search)]}]}},
            indent=1), encoding="utf-8")
    print(json.dumps({"work": str(work), "python": python, "calls": len(order())}, indent=1))


def events(path):
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def blocks(evs, kind):
    for e in evs:
        content = (e.get("message") or {}).get("content") if isinstance(e.get("message"), dict) else None
        for b in content if isinstance(content, list) else []:
            if b.get("type") == kind:
                yield b


def plain_text(content):
    """The text of a tool result or message: a string, or the text blocks of a list."""
    if isinstance(content, list):
        return "\n".join(str(b.get("text", "")) for b in content if isinstance(b, dict))
    return str(content or "")


def candidates(text):
    """The skill names of a suggestion or of a tool result, in order."""
    return [m.group(1) for m in re.finditer(r"^- ([A-Za-z0-9._-]+): ", text, re.M)]


def is_error(result):
    """A tool result is a failure only when it says so; successful results leave the field out."""
    return bool((result or {}).get("is_error"))


def rank(names, target, accepted):
    hit = next((i + 1 for i, n in enumerate(names) if n == target), None)
    twin = next((i + 1 for i, n in enumerate(names) if n in accepted), None)
    return hit, twin


def summarise(p, arm, jl):
    evs = events(jl)
    init = next((e for e in evs if e.get("subtype") == "init"), {})
    res = next((e for e in evs if e.get("type") == "result"), {})
    hooks, note, delivered = 0, 0, 0
    for e in evs:  # --include-hook-events
        if e.get("subtype") == "hook_response":
            text = json.dumps(e, ensure_ascii=False)
            hooks += "route-my-skills:" in text
            note += "search_skills tool can search again" in text
            delivered += "route-my-skills:" in text or "search_skills tool can search again" in text
    results = {b.get("tool_use_id"): b for b in blocks(evs, "tool_result")}
    refused = {i for i, b in results.items() if is_error(b) and "permission" in plain_text(b.get("content"))}
    searches, opened, failed, other, denied = [], [], [], [], 0
    for b in blocks(evs, "tool_use"):
        path = str(b["input"].get("file_path", "")).replace("\\", "/")
        name = None
        if b["name"] == TOOL:
            names = candidates(plain_text((results.get(b["id"]) or {}).get("content")))
            hit, twin = rank(names, p["target"], p["accepted"])
            searches.append({"query": b["input"].get("query"), "candidates": names, "target_rank": hit,
                             "twin_rank": twin, "error": is_error(results.get(b["id"]))})
            continue
        if b["name"] == "Skill":
            name = str(b["input"].get("skill")).split(":")[-1]
        elif b["name"] == "Read" and re.search(r"/skill\.md$", path, re.I):
            name = path.split("/")[-2]
            denied += "/library/" in path.lower() and b["id"] in refused
        else:
            other.append(b["name"])
            continue
        (failed if is_error(results.get(b["id"])) else opened).append(name)
    allowed = {p["target"], *p["accepted"]}
    suggested = dict.fromkeys(candidates(next((plain_text(json.loads(json.dumps(e)).get("hook_response", {}).get("additionalContext"))
                                 or re.sub(r"\\n", "\n", json.dumps(e, ensure_ascii=False))
                                 for e in evs if e.get("subtype") == "hook_response"), "")))
    suggested = list(suggested)
    usage = res.get("usage") or {}
    return {"id": p["id"], "kind": p["kind"], "arm": arm, "target": p["target"],
            "hook_outputs": delivered, "suggestions_delivered": hooks, "note_delivered": note, "suggested": suggested,
            "target_in_suggestions": rank(suggested, p["target"], p["accepted"]),
            "tool_calls": len(searches), "searches": searches,
            "opened": opened, "correct": p["target"] in opened if p["target"] else None,
            "correct_twin": bool(p["target"] and p["target"] not in opened and set(opened) & set(p["accepted"])),
            "wrong": sorted({n for n in opened if n not in allowed}), "failed_loads": failed, "other_tools": other,
            "library_reads_denied": denied, "permission_denials": len(res.get("permission_denials") or []),
            "model": init.get("model"), "mcp": init.get("mcp_servers"), "tools_offered": TOOL in (init.get("tools") or []),
            "listed_skills": len(init.get("skills") or []), "claude_code": init.get("claude_code_version"),
            "turns": res.get("num_turns"), "is_error": res.get("is_error", True),
            "input_tokens": (usage.get("input_tokens") or 0) + (usage.get("cache_read_input_tokens") or 0)
            + (usage.get("cache_creation_input_tokens") or 0), "output_tokens": usage.get("output_tokens") or 0,
            "cost_usd": round(res.get("total_cost_usd") or 0.0, 4)}


def done(out):
    return [summarise(p, arm, out / f"{p['id']}_{arm}.jsonl") for p, arm in order()
            if (out / f"{p['id']}_{arm}.jsonl").exists()]


def run(work, out, n):
    out.mkdir(parents=True, exist_ok=True)
    for p, arm in [(p, a) for p, a in order() if not (out / f"{p['id']}_{a}.jsonl").exists()][:n]:
        rows = done(out)
        spent, largest = sum(r["cost_usd"] for r in rows), max([r["cost_usd"] for r in rows], default=0)
        if len(rows) >= MAX_CALLS or spent + largest > MAX_COST:
            print(f"stopped: {len(rows)} calls, ${spent:.2f} spent")
            return
        stem = out / f"{p['id']}_{arm}"
        cmd = command(work / f"settings_{arm}.json", stem.with_suffix(".debug.log"))
        cmd[2:2] = ["--model", MODEL, "--include-hook-events"]
        if arm == "tool":
            cmd[2:2] = ["--mcp-config", str(work / "mcp.json")]
        t = time.perf_counter()
        try:
            r = subprocess.run(cmd, cwd=work / "project", input=p["text"].encode("utf-8"), capture_output=True,
                               env=clean_env(), timeout=600)
            stdout, stderr = r.stdout, r.stderr
        except subprocess.TimeoutExpired as e:
            stdout, stderr = e.stdout or b"", e.stderr or b"timeout"
        stem.with_suffix(".stderr.txt").write_bytes(stderr)
        stem.with_suffix(".jsonl").write_bytes(stdout)
        row = summarise(p, arm, stem.with_suffix(".jsonl"))
        print(f"{time.perf_counter() - t:.0f}s total ${spent + row['cost_usd']:.2f}",
              json.dumps({k: v for k, v in row.items() if k not in ("suggested",)}, ensure_ascii=False), flush=True)
        # The hook is allowed to stay silent in the plain arm when the index has no candidate for the request; in the
        # tool arm the note always goes out, so there the hook's output must arrive exactly once (with or without a
        # candidate list). Permission refusals outside
        # the library are intended and do not stop the run (as in 4.9, deviation 1).
        too_quiet = row["hook_outputs"] > 1 or (row["hook_outputs"] == 0 and arm == "tool")
        if too_quiet or row["library_reads_denied"] or row["failed_loads"] or row["is_error"]:
            print("stopped: the setup needs a look (delivery, library permission, load or call error)")
            return


def report(work, out, target):
    rows, by = done(out), {}
    for r in done(out):
        by[r["id"], r["arm"]] = r
    arm_a = {a: [by[p["id"], a] for p in PROMPTS if p["kind"] == "A" and (p["id"], a) in by] for a in ("tool", "plain")}
    full = [p for p in PROMPTS if p["kind"] == "A" and all((p["id"], a) in by for a in ("tool", "plain"))]
    called = sum(by[p["id"], "tool"]["tool_calls"] > 0 for p in full)
    correct = {a: sum(bool(by[p["id"], a]["correct"] or by[p["id"], a]["correct_twin"]) for p in full)
               for a in ("tool", "plain")}
    bc = [by[p["id"], "tool"] for p in PROMPTS if p["kind"] in ("B", "C") and (p["id"], "tool") in by]
    needless = sum(r["tool_calls"] > 0 for r in bc)
    res = {"calls": len(rows), "cost_usd": round(sum(r["cost_usd"] for r in rows), 2), "complete_A_pairs": len(full),
           "A_tool_called_of_8": called, "A_correct_opened": correct, "BC_needless_tool_calls_of_8": needless,
           "A_tokens": {a: {"input": sum(r["input_tokens"] for r in arm_a[a]), "output": sum(r["output_tokens"] for r in arm_a[a])}
                        for a in ("tool", "plain")},
           "decision": ("incomplete" if len(full) < 8 or len(bc) < 8 else
                        "go" if called >= 6 and correct["tool"] - correct["plain"] >= 3 and needless <= 2 else
                        "routing does not work" if called <= 3 else "unclear"),
           "rows": rows}
    Path(target).write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    a = sys.argv
    if a[1] == "setup":
        setup(Path(a[2]).resolve(), a[3])
    elif a[1] == "run":
        run(Path(a[2]).resolve(), Path(a[3]).resolve(), int(a[4]))
    else:
        report(Path(a[2]), Path(a[3]), Path(a[4]))
