"""Does the search note help on English messages too? Design, rule and limits: docs/PLAN.md, 4.19.

Usage (`run` makes "the next n calls", continues where it stopped, and applies the stop rules between the steps):
  python note_trial.py split  <index_db>                        no calls; puts the requests in groups, writes split.json
  python note_trial.py setup  <work_dir> <index_db> <router_src>  no calls; also checks that this index gives the same split
  python note_trial.py run    <work_dir> <out_dir> <n>          at most 48 calls: B and C, then A with the note, then A without
  python note_trial.py report <work_dir> <out_dir> <json>       no calls
Arms: "note" is a copy of the router whose hook adds the note to every message; "plain" is the router as it is. Both have
the search tool. The calls, the budget and the parsing come from phases 4 and 7. Raw outputs stay in <out_dir>, outside
the repository. `run` prints no result of group A, so that nobody sees it before the end.
"""
import importlib.util
import json
import random
import shutil
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
from route_my_skills.search import open_index, search  # noqa: E402

# A private copy of the phase 7 module, which has its own copy of phase 4's; their settings are not changed elsewhere.
_spec = importlib.util.spec_from_file_location("native_for_note", HERE.parent / "phase7" / "native.py")
n7 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(n7)
q = n7.q

DATA = json.loads((HERE / "note_prompts.json").read_text(encoding="utf-8"))
SPLIT = HERE / "split.json"
SIZE = {"A": 20, "B": 4}
MAX_UNNEEDED, MIN_OPENED = 2, 8  # the stop rules after step 1 and step 2
MAX_CALL = 1.00
SEED = 20270102
NOTE = "search_skills tool can search again"
GATE = "if search_note and looks_turkish(text)"
q.MAX_COST = 9.0


def load_split(split=None):
    """{id: request} from split.json, for this module and the two it uses."""
    split = split or json.loads(SPLIT.read_text(encoding="utf-8"))
    by = {r["id"]: {**DATA["candidates"][r["candidate"]], "id": r["id"], "kind": r["id"][0].upper(), "lang": "en"}
          for r in split["requests"]}
    by.update({f"c{i}": {"id": f"c{i}", "kind": "C", "lang": "en", "target": None, "accepted": [], "text": t}
               for i, t in enumerate(DATA["no_skill"], 1)})
    n7.BY_ID = q.BY_ID = by
    n7.PROMPTS = q.PROMPTS = list(by.values())
    return by


# ---------------------------------------------------------------- split and setup

def make_split(index):
    """In draw order: the first 20 requests without a right skill in the top 5, and the first 4 with one."""
    rows, count = [], {"A": 0, "B": 0}
    with closing(open_index(index)) as db:
        for i, c in enumerate(DATA["candidates"]):
            top = [h[0] for h in search(db, c["text"], 5)]
            kind = "B" if {c["target"], *c["accepted"]} & set(top) else "A"
            count[kind] += 1
            if count[kind] <= SIZE[kind]:
                rows.append({"id": f"{kind.lower()}{count[kind]}", "candidate": i, "target": c["target"], "suggested": top})
    if any(count[k] < SIZE[k] for k in SIZE):
        raise SystemExit(f"not enough requests: {count}")
    return {"found": count, "requests": rows}


def always_note(src):
    """Change the copied hook so that the note does not depend on the language. Nothing else differs between the arms."""
    f = Path(src) / "route_my_skills" / "hook.py"
    text = f.read_text(encoding="utf-8")
    if text.count(GATE) != 1:
        raise SystemExit("hook.py is not the version this trial was written for")
    f.write_text(text.replace(GATE, "if search_note"), encoding="utf-8", newline="\n")


def setup(work, index, src):
    if work.exists():
        raise SystemExit(f"{work} exists; use a new folder")
    if make_split(index) != json.loads(SPLIT.read_text(encoding="utf-8")):
        raise SystemExit("this index does not give the split in split.json")
    with closing(sqlite3.connect(index)) as db:
        rows = db.execute("SELECT name, path FROM skills").fetchall()
    outside = [p for _, p in rows if n7.rule_path(Path(p).parent.parent).lower() != q.LIBRARY.lower()]
    if outside:
        raise SystemExit(f"{len(outside)} skills are not in {q.LIBRARY}, for example {outside[0]}")
    src = Path(src).resolve()
    q.setup(work, index, src)
    shutil.rmtree(work / "project_none")
    (work / "settings_none.json").unlink()
    (work / "project_router").rename(work / "project")
    shutil.copytree(src, work / "src_note", ignore=shutil.ignore_patterns("__pycache__"))
    always_note(work / "src_note")
    plain = json.loads((work / "settings_router.json").read_text(encoding="utf-8"))
    (work / "settings_router.json").rename(work / "settings_plain.json")
    args = plain["hooks"]["UserPromptSubmit"][0]["hooks"][0]["args"]
    entry = str(src / "route_my_skills" / "_hook_entry.py")
    args[args.index(entry)] = str(work / "src_note" / "route_my_skills" / "_hook_entry.py")
    (work / "settings_note.json").write_text(json.dumps(plain, indent=1), encoding="utf-8")
    (work / "catalog.json").write_text(json.dumps(sorted(n for n, _ in rows)), encoding="utf-8")
    print(json.dumps({"skills": len(rows), "split": "same"}))


# ---------------------------------------------------------------- calls

def steps():
    """[(name, [(id, arm)])] in the order of the plan; requests inside a step are shuffled."""
    ids = {k: [i for i, p in q.BY_ID.items() if p["kind"] == k] for k in "ABC"}
    first, a = ids["B"] + ids["C"], ids["A"]
    random.Random(SEED).shuffle(first)
    random.Random(SEED + 1).shuffle(a)
    return [("1", [(i, "note") for i in first]), ("2", [(i, "note") for i in a]), ("3", [(i, "plain") for i in a])]


def row_of(work, out, pid, arm):
    f = out / "answers" / f"{pid}_{arm}.jsonl"
    if not f.exists():
        return None
    names = set(json.loads((work / "catalog.json").read_text(encoding="utf-8")))
    row, evs = n7.answer_row(pid, arm, f, names), q.events(f)
    init = next((e for e in evs if e.get("subtype") == "init"), {})
    row["listed"] = len((names & set(init.get("skills") or [])) - n7.BUNDLED)
    row["note"] = any(e.get("subtype") == "hook_response" and NOTE in json.dumps(e) for e in evs)
    row["failed_loads"] = sorted(set(row["failed_loads"]) & names)
    return row


def trouble(row, version):
    if row["model"] != q.MODEL:
        return f"model {row['model']}"
    if version and row["claude_code"] != version:
        return f"Claude Code changed from {version} to {row['claude_code']}"
    if row["hook_outputs"] != 1 or "connected" not in row["mcp"] or not row["tool_offered"]:
        return "the hook or the search tool did not reach the call"
    if row["note"] != (row["arm"] == "note"):
        return "the note is missing in the note arm, or present in the plain arm"
    if row["listed"]:
        return "Claude Code lists catalog skills"
    if row["library_reads_denied"] or row["failed_loads"]:
        return "a skill could not be opened"
    if row["cost_usd"] > MAX_CALL:
        return f"this call cost ${row['cost_usd']}, more than ${MAX_CALL}"
    return None


def verdict(rows):
    """What the finished steps say: a decision, or None while the next step may start. rows: {(id, arm): row}."""
    s1, s2, s3 = ([rows.get(k) for k in keys] for _, keys in steps())
    if None in s1:
        return None
    if sum(bool(r["tool_calls"]) for r in s1) > MAX_UNNEEDED:
        return "stopped after step 1: unneeded searches"
    if None in s2:
        return None
    if sum(r["correct"] for r in s2) < MIN_OPENED:
        return "stopped after step 2: does not help enough"
    if None in s3:
        return None
    note, plain = pairs(s2, s3)
    return "show the note" if note > plain and q.sign_test(note, plain) < 0.05 else "unclear, keep today's behaviour"


def pairs(s2, s3):
    """How many requests only the note arm got right, and how many only the plain arm."""
    return (sum(a["correct"] and not b["correct"] for a, b in zip(s2, s3)),
            sum(b["correct"] and not a["correct"] for a, b in zip(s2, s3)))


def all_rows(work, out):
    got = {(i, arm): row_of(work, out, i, arm) for _, keys in steps() for i, arm in keys}
    return {k: r for k, r in got.items() if r}


def run(work, out, n):
    (out / "answers").mkdir(parents=True, exist_ok=True)
    rows = all_rows(work, out)
    version = next((r["claude_code"] for r in rows.values()), None)
    for step, keys in steps():
        for pid, arm in keys:
            if (pid, arm) in rows:
                continue
            end = verdict(rows)
            if end or n <= 0:
                print(f"finished: {end}" if end else f"{len(rows)} calls done, ${q.spent(out):.2f}; next is step {step}")
                return
            n -= 1
            stem = out / "answers" / f"{pid}_{arm}"
            cmd = q.base_cmd(work, stem, arm=arm)
            cmd[2:2] = ["--mcp-config", str(work / "mcp.json")]  # phase 4 adds it only for an arm named "router"
            got, stop = q.call(out, stem, cmd, q.BY_ID[pid]["text"], work / "project", q.phase_cost(out, "answers", 0.35))
            if stop:
                print("stopped:", stop)
                return
            if got.get("retry"):
                print("the call failed; run the same command again to repeat it once")
                return
            row = rows[pid, arm] = row_of(work, out, pid, arm)
            print(f"${q.spent(out):.2f}", json.dumps({"step": step, "id": pid, "arm": arm, "cost_usd": row["cost_usd"],
                                                      "used": got["used"]}), flush=True)
            bad = trouble(row, version)
            version = version or row["claude_code"]
            if bad:
                print("stopped:", bad, "- ask the user before going on")
                return
    print(f"finished: {verdict(rows)}")


# ---------------------------------------------------------------- report

def report(work, out, target):
    rows = all_rows(work, out)
    s1, s2, s3 = ([rows[k] for k in keys if k in rows] for _, keys in steps())
    res = {"calls": len(rows), "cost_usd": round(q.spent(out), 2), "decision": verdict(rows) or "incomplete",
           "claude_code": sorted({str(r["claude_code"]) for r in rows.values()}),
           "unneeded_searches": {k: sum(bool(r["tool_calls"]) for r in s1 if r["kind"] == k) for k in "BC"}}
    if len(s2) == len(s3) == SIZE["A"]:
        note, plain = pairs(s2, s3)
        res["pairs"] = {"note_only": note, "plain_only": plain, "mcnemar_p": round(q.sign_test(note, plain), 4)}
    for name, mine in (("note", s2), ("plain", s3)):
        res[f"A_{name}"] = {"requests": len(mine), "correct": sum(r["correct"] for r in mine),
                            "searched": sum(bool(r["tool_calls"]) for r in mine),
                            "wrong_only": sum(bool(r["wrong"]) and not r["correct"] for r in mine),
                            **{f"mean_{k}": n7.mean([r[k] for r in mine]) for k in ("input_tokens", "output_tokens", "cost_usd")}}
    res["answers"] = list(rows.values())
    Path(target).write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "answers"}, indent=1))
    return res


if __name__ == "__main__":
    a = sys.argv
    if a[1] == "split":
        made = make_split(a[2])
        SPLIT.write_text(json.dumps(made, indent=1) + "\n", encoding="utf-8")
        print(made["found"])
    else:
        load_split()
        if a[1] == "setup":
            setup(Path(a[2]).resolve(), Path(a[3]).resolve(), a[4])
        elif a[1] == "run":
            run(Path(a[2]).resolve(), Path(a[3]).resolve(), int(a[4]))
        else:
            report(Path(a[2]).resolve(), Path(a[3]).resolve(), Path(a[4]))
