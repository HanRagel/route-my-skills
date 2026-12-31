"""Router against a normal install of the same skills. Design, rule and limits: docs/PLAN.md, 4.16.

Usage (every phase runs "the next n calls" and continues where it stopped):
  python native.py setup    <work_dir> <index_db> <router_src>   no calls; copies the skills of the index
  python native.py answers  <work_dir> <out_dir> <n>             60 calls: both arms of each request
  python native.py report   <work_dir> <out_dir> <json>          no calls; main result, works before scoring too
Only if the user wants the blind scoring as well (secondary, not part of the decision):
  python native.py criteria <work_dir> <out_dir> <n>             2 calls
  python native.py score    <work_dir> <out_dir> <n>             60 calls
The calls, the budget, the blind scoring and the parsing come from experiments/phase4/quality.py. All phases share one
budget (MAX_COST). Raw outputs stay in <out_dir>, outside the repository.
"""
import importlib.util
import json
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
# A private copy of the phase 4 module, so that its own settings and tests are not changed by the lines below.
_spec = importlib.util.spec_from_file_location("quality_for_native", HERE.parent / "phase4" / "quality.py")
q = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(q)

ARMS = ("router", "native")
# Claude Code 2.1.358 ships these skills itself and the catalog has the same name, so the init event lists them even when
# no skill of the catalog is installed. Found by the first call; see "Sapma 1" in PLAN.md, 4.16.
BUNDLED = {"debug"}
MAX_CALL = 1.00  # stop and ask when one answer costs more than this; 0.50 until call 11 ("Sapma 3" in PLAN.md, 4.16)
PROMPTS = json.loads((HERE / "native_prompts.json").read_text(encoding="utf-8"))["prompts"]
BY_ID = {p["id"]: p for p in PROMPTS}
q.ARMS, q.PROMPTS, q.BY_ID, q.MAX_COST, q.SEED = ARMS, PROMPTS, BY_ID, 21.0, 20261231
q.criteria_groups = lambda: [[p["id"] for p in PROMPTS[:15]], [p["id"] for p in PROMPTS[15:]]]


_call = q.call


def call(out, stem, *args):
    """Phase 4's call. A call cut off by the usage window is not a failure of the call: its file is kept under another
    name, so its cost still counts, but it does not use up the one repeat that a failed call gets."""
    before = set(stem.parent.glob(f"{stem.name}.failed*"))
    row, stop = _call(out, stem, *args)
    if stop and stop.startswith("usage limit"):
        for f in set(stem.parent.glob(f"{stem.name}.failed*")) - before:
            n = len(list(stem.parent.glob(f"window-{stem.name}-*.failed")))
            f.rename(stem.parent / f"window-{stem.name}-{n + 1}.failed")
    return row, stop


q.call = call  # the scoring in phase 4's module uses it too


# ---------------------------------------------------------------- setup

def rule_path(path):
    """The form that Claude Code's permission rules use: //c/folder on Windows, //folder elsewhere."""
    return "//" + path.drive[0].lower() + path.as_posix()[2:] if path.drive else "/" + path.as_posix()


def setup(work, index, src):
    """Both arms get the skills of the index: the router reads them in the library, Claude Code lists the copies."""
    if (work / "project_native").exists():
        raise SystemExit(f"{work} is already set up; use a new folder")
    with closing(sqlite3.connect(index)) as db:
        paths = [Path(p) for (p,) in db.execute("SELECT path FROM skills ORDER BY id")]
    outside = [str(p) for p in paths if rule_path(p.parent.parent).lower() != q.LIBRARY.lower()]
    if outside:
        raise SystemExit(f"{len(outside)} skills are not in {q.LIBRARY}, for example {outside[0]}")
    names = {p.parent.name for p in paths}
    missing = sorted({n for r in PROMPTS for n in (r["target"], *r["accepted"])} - names)
    if missing:
        raise SystemExit(f"not in the index: {missing}")
    q.setup(work, index, src)  # router project, MCP and hook settings, bare settings
    shutil.rmtree(work / "project_none", ignore_errors=True)
    (work / "settings_none.json").unlink()
    skills = work / "project_native" / ".claude" / "skills"
    for p in paths:
        shutil.copytree(p.parent, skills / p.parent.name)
    git = ["git", "-C", str(work / "project_native"), "-c", "user.name=rms-test", "-c", "user.email=rms-test@example.invalid"]
    subprocess.run(["git", "init", "-q", str(work / "project_native")], check=True)
    subprocess.run(git + ["add", "-A"], check=True)
    subprocess.run(git + ["commit", "-q", "-m", "test fixture"], check=True)
    # The same read rule in both arms, so that only the hook, the MCP tool and the place of the skills differ.
    (work / "settings_native.json").write_text(json.dumps(
        {"permissions": {"allow": [f"Read({q.LIBRARY}/**)"]}}, indent=1), encoding="utf-8")
    print(json.dumps({"skills_in_both_arms": len(paths)}))


# ---------------------------------------------------------------- phase: answers

def catalog(work):
    return {p.name for p in (work / "project_native" / ".claude" / "skills").iterdir()}


def first_context(evs):
    """Input tokens of the first model request: what the listing or the hook adds before any skill is opened."""
    for e in evs:
        usage = (e.get("message") or {}).get("usage") if e.get("type") == "assistant" else None
        if usage:
            return sum(usage.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
    return None


def answer_row(pid, arm, path, names):
    """Phase 4's row, plus: accepted twins count as correct, and only skills of the catalog count as wrong."""
    row, evs = q.answer_row(pid, arm, path), q.events(path)
    init = next((e for e in evs if e.get("subtype") == "init"), {})
    listed = names & set(init.get("skills") or [])
    if arm == "router":
        listed -= BUNDLED
    good = {BY_ID[pid]["target"], *BY_ID[pid]["accepted"]}
    reads = [str(b["input"].get("file_path", "")).replace("\\", "/").lower() for b in q.blocks(evs, "tool_use")
             if b["name"] == "Read"]
    row.update(correct=bool(good & set(row["opened"])), target_opened=BY_ID[pid]["target"] in row["opened"],
               wrong=sorted((set(row["opened"]) - good) & names), listed=len(listed),
               library_reads=sum("/library/" in r for r in reads), first_context=first_context(evs),
               claude_code=init.get("claude_code_version"))
    return row


def setup_trouble(row, names, version):
    """Why the arms are not what the plan says, or None."""
    arm = row["arm"]
    if row["model"] != q.MODEL:
        return f"model {row['model']}"
    if version and row["claude_code"] != version:
        return f"Claude Code changed from {version} to {row['claude_code']}"
    if arm == "router":
        if row["hook_outputs"] != 1 or "connected" not in row["mcp"] or not row["tool_offered"]:
            return "the hook or the search tool did not reach the router arm"
        if row["listed"]:
            return "the router arm lists catalog skills"
    else:
        if row["hook_outputs"] or row["mcp"] or row["library_reads"]:
            return "a trace of the router in the native arm"
        if row["listed"] != len(names):
            return f"the native arm lists {row['listed']} of {len(names)} skills"
    # Some of Claude Code's own skills ask for permission, which nobody can give here ("Sapma 2" in PLAN.md, 4.16).
    if row["library_reads_denied"] or names & set(row["failed_loads"]):
        return "a skill could not be opened"
    return None


def answer_rows(work, out):
    names = catalog(work)
    files = [(pid, arm, out / "answers" / f"{pid}_{arm}.jsonl") for pid, arm in q.pair_order()]
    return [answer_row(pid, arm, f, names) for pid, arm, f in files if f.exists()]


def run_answers(work, out, n):
    (out / "answers").mkdir(parents=True, exist_ok=True)
    names, done = catalog(work), answer_rows(work, out)
    version = done[0]["claude_code"] if done else None
    todo = [(pid, arm) for pid, arm in q.pair_order() if not (out / "answers" / f"{pid}_{arm}.jsonl").exists()]
    for pid, arm in todo[:n]:
        stem = out / "answers" / f"{pid}_{arm}"
        cmd = q.base_cmd(work, stem, arm=arm)
        row, stop = q.call(out, stem, cmd, BY_ID[pid]["text"], work / f"project_{arm}", q.phase_cost(out, "answers", 0.42))
        if stop:
            print("stopped:", stop)
            return
        if row.get("retry"):
            print("the call failed; run the same command again to repeat it once")
            return
        r = answer_row(pid, arm, stem.with_suffix(".jsonl"), names)
        version = version or r["claude_code"]
        print(f"${q.spent(out):.2f}", json.dumps({k: v for k, v in r.items() if k != "searches"}, ensure_ascii=False),
              flush=True)
        trouble = setup_trouble(r, names, version)
        if not trouble and r["cost_usd"] > MAX_CALL:
            trouble = f"this call cost ${r['cost_usd']}, more than ${MAX_CALL}"
        if trouble:
            print("stopped:", trouble, "- ask the user before going on")
            return


# ---------------------------------------------------------------- report

def decide(pairs):
    """pairs: {id: (router correct, native correct)}. Exact two-sided McNemar test on the pairs that differ."""
    router = sum(r and not n for r, n in pairs.values())
    native = sum(n and not r for r, n in pairs.values())
    p = q.sign_test(router, native)
    if len(pairs) < len(PROMPTS):
        decision = "incomplete"
    elif p < 0.05:
        decision = "router better" if router > native else "router worse"
    else:
        decision = "unclear"
    return {"pairs": len(pairs), "router_only": router, "native_only": native,
            "both": sum(r and n for r, n in pairs.values()), "neither": sum(not r and not n for r, n in pairs.values()),
            "mcnemar_p": round(p, 4), "decision": decision}


def mean(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 4) if values else None


def report(work, out, target):
    rows = answer_rows(work, out)
    by = {(r["id"], r["arm"]): r for r in rows}
    ids = [p["id"] for p in PROMPTS if all((p["id"], a) in by for a in ARMS)]
    res = {"calls": {"answers": len(rows)}, "cost_usd": round(q.spent(out), 2),
           "main": decide({i: tuple(by[i, a]["correct"] for a in ARMS) for i in ids}),
           "claude_code": sorted({str(r["claude_code"]) for r in rows}), "arms": {}}
    for a in ARMS:
        mine = [by[i, a] for i in ids]
        res["arms"][a] = {
            "correct": sum(r["correct"] for r in mine), "target_itself": sum(r["target_opened"] for r in mine),
            "correct_by_language": {lang: sum(r["correct"] for r in mine if r["lang"] == lang) for lang in ("tr", "en")},
            "wrong_only": sum(bool(r["wrong"]) and not r["correct"] for r in mine),
            "no_catalog_skill": sum(not r["wrong"] and not r["correct"] for r in mine),
            **{f"mean_{k}": mean([r[k] for r in mine])
               for k in ("first_context", "input_tokens", "output_tokens", "turns", "cost_usd", "answer_chars")}}
    scores = q.score_rows(out)
    if scores:
        win = q.winners(scores)
        got = {w: sum(v == w for v in win.values()) for w in (*ARMS, "tie")}
        res["calls"]["scores"] = len(scores)
        res["blind_scoring_secondary"] = {**got, "pairs_scored_twice": sum(v is not None for v in win.values()),
                                          "sign_test_p": round(q.sign_test(got["router"], got["native"]), 4),
                                          "unparsed": sum(bool(s.get("unparsed")) for s in scores)}
        res["winners"], res["scores"] = win, scores
    res["answers"] = rows
    Path(target).write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k not in ("answers", "scores", "winners")}, indent=1))
    return res


if __name__ == "__main__":
    a = sys.argv
    if a[1] == "setup":
        setup(Path(a[2]).resolve(), a[3], a[4])
    elif a[1] == "report":
        report(Path(a[2]).resolve(), Path(a[3]).resolve(), Path(a[4]))
    else:
        {"answers": run_answers, "criteria": q.run_criteria, "score": q.run_score}[a[1]](
            Path(a[2]).resolve(), Path(a[3]).resolve(), int(a[4]))
