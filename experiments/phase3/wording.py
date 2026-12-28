"""Does the wording of the suggestion change whether the model opens the skill? Design and rule: docs/PLAN.md, 4.9.

Usage:
  python wording.py setup  <work_dir> <index_db>            fixed candidates and two settings files; no calls
  python wording.py run    <work_dir> <out_dir> <n_calls>   the next calls of the fixed order (24 in all), no retries
  python wording.py report <work_dir> <out_dir> <json>
Both arms get the same five candidates in the same order from the same lookup hook; only the first line differs.
Raw outputs stay in <out_dir>, outside the repository.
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
from route_my_skills import hook  # noqa: E402
from route_my_skills.index import SkillIndex  # noqa: E402

MODEL, MAX_COST, MAX_CALLS = "claude-opus-5-6", 4.0, 24
HEADS = {"cautious": hook.HEAD, "plain": "route-my-skills: skills matching this message —"}
HOOK = '''import json, sys
data = json.loads(sys.stdin.buffer.read())
text = json.load(open(sys.argv[1], encoding="utf-8")).get(data.get("prompt", "").strip())
if text:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}))
'''
PROMPTS = json.loads((Path(__file__).with_name("wording_prompts.json")).read_text(encoding="utf-8"))["prompts"]


def order():
    """Both arms of a request run back to back; the arm that goes first alternates."""
    arms = list(HEADS)
    return [(p, arm) for i, p in enumerate(PROMPTS) for arm in (arms if i % 2 == 0 else arms[::-1])]


def setup(work, index):
    work.mkdir(parents=True)
    (work / "project").mkdir()
    subprocess.run(["git", "init", "-q", str(work / "project")], check=True)
    (work / "lookup_hook.py").write_text(HOOK, encoding="utf-8")
    idx, tables, names = SkillIndex.load(index), {a: {} for a in HEADS}, {}
    for p in PROMPTS:
        hits = [(e["name"], e["description"], e["path"], s) for e, s in idx.route(hook.request_text(p["text"]), 5)]
        names[p["id"]] = [h[0] for h in hits]
        assert len(hits) == 5 and (p["target"] is None or p["target"] in names[p["id"]]), p["id"]
        lines = hook.suggestion(hits).split("\n")
        for arm, head in HEADS.items():
            tables[arm][p["text"]] = "\n".join([head] + lines[1:])
    idx.close()
    for arm, table in tables.items():
        (work / f"{arm}.json").write_text(json.dumps(table, ensure_ascii=False, indent=1), encoding="utf-8")
        cmd = {"type": "command", "command": sys.executable, "timeout": 10,
               "args": ["-I", str(work / "lookup_hook.py"), str(work / f"{arm}.json")]}
        (work / f"settings_{arm}.json").write_text(json.dumps(
            {"permissions": {"allow": ["Read(//c/rms-phase0/library/**)"]},
             "hooks": {"UserPromptSubmit": [{"hooks": [cmd]}]}}, indent=1), encoding="utf-8")
    (work / "candidates.json").write_text(json.dumps(names, indent=1), encoding="utf-8")
    print(json.dumps(names, indent=1))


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


def summarise(p, arm, jl):
    evs = events(jl)
    init = next((e for e in evs if e.get("subtype") == "init"), {})
    res = next((e for e in evs if e.get("type") == "result"), {})
    delivered = 0
    for e in evs:  # --include-hook-events
        if e.get("subtype") == "hook_response" and "route-my-skills:" in json.dumps(e):
            delivered += 1
    failed = {b.get("tool_use_id"): bool(b.get("is_error")) for b in blocks(evs, "tool_result")}
    refused = {b.get("tool_use_id") for b in blocks(evs, "tool_result") if b.get("is_error") and "permission" in str(b.get("content"))}
    opened, errors, other, library_denied = [], [], [], 0
    for b in blocks(evs, "tool_use"):
        path = str(b["input"].get("file_path", "")).replace("\\", "/")
        library_denied += b["name"] == "Read" and "/library/" in path.lower() and b["id"] in refused
        if b["name"] == "Skill":
            name = str(b["input"].get("skill")).split(":")[-1]
        elif b["name"] == "Read" and re.search(r"/skill\.md$", path, re.I):
            name = path.split("/")[-2]
        else:
            other.append(b["name"])
            continue
        (errors if failed.get(b["id"], True) else opened).append(name)
    allowed = {p["target"], *p.get("neutral", [])}
    return {"id": p["id"], "lang": p["lang"], "arm": arm, "target": p["target"], "suggestions_delivered": delivered,
            "opened": opened, "correct": p["target"] in opened if p["target"] else None,
            "wrong": sorted({n for n in opened if n not in allowed}), "failed_loads": errors, "other_tools": other,
            "library_reads_denied": library_denied,
            "permission_denials": len(res.get("permission_denials") or []), "model": init.get("model"),
            "listed_skills": len(init.get("skills") or []), "claude_code": init.get("claude_code_version"),
            "mcp": len(init.get("mcp_servers") or []), "turns": res.get("num_turns"), "is_error": res.get("is_error", True),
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
        t = time.perf_counter()
        try:
            r = subprocess.run(cmd, cwd=work / "project", input=p["text"].encode("utf-8"), capture_output=True,
                               env=clean_env(), timeout=300)
            stdout, stderr = r.stdout, r.stderr
        except subprocess.TimeoutExpired as e:
            stdout, stderr = e.stdout or b"", e.stderr or b"timeout"
        stem.with_suffix(".stderr.txt").write_bytes(stderr)
        stem.with_suffix(".jsonl").write_bytes(stdout)
        row = summarise(p, arm, stem.with_suffix(".jsonl"))
        print(f"{time.perf_counter() - t:.0f}s total ${spent + row['cost_usd']:.2f}", json.dumps(row), flush=True)
        if row["suggestions_delivered"] != 1 or row["library_reads_denied"] or row["failed_loads"] or row["is_error"]:
            print("stopped: the setup needs a look (delivery, permission, load or call error)")
            return


def report(work, out, target):
    rows = done(out)
    by = {(r["id"], r["arm"]): r for r in rows}
    complete = [p for p in PROMPTS if all((p["id"], a) in by and not by[p["id"], a]["is_error"] for a in HEADS)]
    correct = {a: sum(bool(by[p["id"], a]["correct"]) for p in complete) for a in HEADS}
    wrong = {a: sum(bool(by[p["id"], a]["wrong"]) for p in complete) for a in HEADS}
    plain = correct["plain"] - correct["cautious"] >= 3 and wrong["plain"] - wrong["cautious"] <= 1
    res = {"calls": len(rows), "cost_usd": round(sum(r["cost_usd"] for r in rows), 2), "complete_pairs": len(complete),
           "requests_with_correct_skill_opened_of_8": correct, "requests_with_wrong_skill_opened_of_12": wrong,
           "decision": "incomplete" if len(complete) < len(PROMPTS) else "plain" if plain else "unclear",
           "both_at_most_3": max(correct.values()) <= 3,
           "candidates": json.loads((work / "candidates.json").read_text(encoding="utf-8")), "rows": rows}
    target.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k not in ("rows", "candidates")}, indent=1))


if __name__ == "__main__":
    a = sys.argv
    if a[1] == "setup":
        setup(Path(a[2]).resolve(), a[3])
    elif a[1] == "run":
        run(Path(a[2]).resolve(), Path(a[3]).resolve(), int(a[4]))
    else:
        report(Path(a[2]), Path(a[3]), Path(a[4]))
