"""Tests for the phase 9 trial script (the search note on English messages). No `claude -p`: every output is a fake."""
import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "experiments" / "phase9"), str(ROOT / "src")]
import note_trial as t  # noqa: E402
from route_my_skills.index import SkillIndex  # noqa: E402

q = t.q
ENGLISH = json.dumps({"prompt": "How do I write a changelog?"})


@pytest.fixture
def work(tmp_path):
    t.load_split()
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / "catalog.json").write_text(
        json.dumps([p["target"] for p in q.PROMPTS if p["target"]] + ["debug"]), encoding="utf-8")
    return tmp_path / "work"


def stream(arm, opened=(), searched=False, cost=0.1, note=None, version="2.1.400", skills=("debug",)):
    note = (arm == "note") if note is None else note
    text = "route-my-skills: skills from a library" + (f" the {t.NOTE} with English keywords" if note else "")
    lines = [{"type": "system", "subtype": "init", "model": q.MODEL, "claude_code_version": version, "skills": list(skills),
              "tools": [q.TOOL], "mcp_servers": [{"name": "rms", "status": "connected"}]},
             {"type": "system", "subtype": "hook_response", "output": text}]
    uses = [("Read", {"file_path": f"C:\\rms-phase0\\library\\{n}\\SKILL.md"}) for n in opened]
    uses += [(q.TOOL, {"query": "x"})] if searched else []
    for i, (name, given) in enumerate(uses):
        lines += [{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"t{i}", "name": name, "input": given}]}},
                  {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": "ok"}]}}]
    lines.append({"type": "result", "is_error": False, "result": "answer", "num_turns": 1, "total_cost_usd": cost,
                  "usage": {"input_tokens": 115, "output_tokens": 7}})
    return "\n".join(json.dumps(x) for x in lines)


def fake(monkeypatch, make):
    """Replace claude. make(id, arm) gives the output. Returns the list of calls made."""
    calls = []

    def run(cmd, input=None, **kw):
        pid = next(i for i, p in q.BY_ID.items() if p["text"].encode() == input)
        arm = Path(cmd[cmd.index("--settings") + 1]).stem.split("_")[1]
        assert cmd.count("--mcp-config") == 1
        calls.append((pid, arm))
        return SimpleNamespace(stdout=make(pid, arm).encode(), stderr=b"")

    monkeypatch.setattr(q.subprocess, "run", run)
    monkeypatch.setattr(q, "command", lambda s, d: ["claude", "-p", "--settings", str(s)])
    return calls


def right(pid, arm):
    target = q.BY_ID[pid]["target"]
    return stream(arm, opened=[target] if target and (arm == "note" or pid[0] == "b") else [])


def test_groups_and_steps(work):
    assert [len(keys) for _, keys in t.steps()] == [8, 20, 20]
    assert len(q.BY_ID) == 28
    for r in json.loads(t.SPLIT.read_text(encoding="utf-8"))["requests"]:
        good = {r["target"], *q.BY_ID[r["id"]]["accepted"]}
        assert bool(good & set(r["suggested"])) == (r["id"][0] == "b")


def test_full_run_in_batches(work, tmp_path, monkeypatch, capsys):
    calls = fake(monkeypatch, right)
    for _ in range(5):
        t.run(work, tmp_path / "out", 10)
    assert len(calls) == len(set(calls)) == 48
    assert "finished: show the note" in capsys.readouterr().out
    res = t.report(work, tmp_path / "out", tmp_path / "r.json")
    assert res["pairs"]["note_only"] == 20 and res["decision"] == "show the note"


def test_stops_after_step_1_on_unneeded_searches(work, tmp_path, monkeypatch, capsys):
    calls = fake(monkeypatch, lambda p, a: stream(a, searched=p in ("b1", "c1", "c2")))
    t.run(work, tmp_path / "out", 48)
    assert len(calls) == 8 and "unneeded searches" in capsys.readouterr().out


@pytest.mark.parametrize("opened, calls_made", [(7, 28), (8, 48)])
def test_stops_after_step_2_below_eight(work, tmp_path, monkeypatch, opened, calls_made):
    good = {f"a{i}" for i in range(1, opened + 1)}
    calls = fake(monkeypatch, lambda p, a: stream(a, opened=[q.BY_ID[p]["target"]] if p in good and a == "note" else []))
    t.run(work, tmp_path / "out", 48)
    assert len(calls) == calls_made


@pytest.mark.parametrize("kw, words", [({"note": False}, "note is missing"), ({"cost": 1.2}, "more than"),
                                       ({"skills": [None]}, "lists catalog skills")])
def test_stops_on_trouble(work, tmp_path, monkeypatch, capsys, kw, words):
    if "skills" in kw:
        kw = {"skills": [q.BY_ID["a1"]["target"]]}
    calls = fake(monkeypatch, lambda p, a: stream(a, **kw))
    t.run(work, tmp_path / "out", 5)
    assert len(calls) == 1 and words in capsys.readouterr().out


def test_budget(work, tmp_path, monkeypatch, capsys):
    calls = fake(monkeypatch, lambda p, a: stream(a, opened=[q.BY_ID[p]["target"]] if p[0] == "a" else [], cost=0.8))
    t.run(work, tmp_path / "out", 48)
    assert len(calls) == 11 and "budget" in capsys.readouterr().out


def test_the_copied_hook_differs_only_by_the_note(tmp_path, monkeypatch):
    src = tmp_path / "src_note"
    shutil.copytree(ROOT / "src" / "route_my_skills", src / "route_my_skills")
    t.always_note(src)
    f = tmp_path / "lib" / "changelog" / "SKILL.md"
    f.parent.mkdir(parents=True)
    f.write_text("---\nname: changelog\ndescription: Write a changelog\n---\nbody\n", encoding="utf-8")
    from route_my_skills import hook
    from route_my_skills.skillmd import load_skill
    idx = SkillIndex.from_skills([load_skill(f)])
    idx.save(tmp_path / "i.db")
    idx.close()
    spec = t.importlib.util.spec_from_file_location("route_my_skills.hook_note", src / "route_my_skills" / "hook.py")
    changed = t.importlib.util.module_from_spec(spec)
    spec.loader.exec_module(changed)
    before, after = (m.respond(ENGLISH, str(tmp_path / "i.db"), True)[2] for m in (hook, changed))
    text = [json.loads(x)["hookSpecificOutput"]["additionalContext"] for x in (before, after)]
    assert text[1] == text[0] + "\n\n" + hook.SEARCH_NOTE
