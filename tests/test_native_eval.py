"""Tests for the phase 7 trial script (router against a normal install). No `claude -p`: every output is a fake."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "experiments" / "phase7"), str(ROOT / "src")]
import native  # noqa: E402
from route_my_skills.index import SkillIndex  # noqa: E402

q = native.q
NAMES = {n for p in native.PROMPTS for n in (p["target"], *p["accepted"])} | {"unrelated-skill"}
PID = next(p["id"] for p in native.PROMPTS if p["accepted"])


@pytest.fixture
def work(tmp_path):
    for n in NAMES:
        (tmp_path / "work" / "project_native" / ".claude" / "skills" / n).mkdir(parents=True)
    return tmp_path / "work"


def stream(arm, opened=(), cost=0.1, listed=None, version="2.1.400", hook=True, limit=False):
    listed = (sorted(NAMES) if arm == "native" else []) if listed is None else listed
    lines = [{"type": "system", "subtype": "init", "model": q.MODEL, "claude_code_version": version,
              "skills": ["code-review", *listed], "tools": [q.TOOL] if arm == "router" else [],
              "mcp_servers": [{"name": "rms", "status": "connected"}] if arm == "router" else []}]
    if arm == "router" and hook:
        lines.append({"type": "system", "subtype": "hook_response", "output": "route-my-skills: skills from a library"})
    lines.append({"type": "assistant", "message": {"content": [], "usage": {
        "input_tokens": 5, "cache_read_input_tokens": 10, "cache_creation_input_tokens": 100}}})
    for i, name in enumerate(opened):
        use = {"type": "tool_use", "id": f"t{i}", "name": "Skill", "input": {"skill": name}} if arm == "native" else {
            "type": "tool_use", "id": f"t{i}", "name": "Read", "input": {"file_path": f"C:\\rms-phase0\\library\\{name}\\SKILL.md"}}
        lines += [{"type": "assistant", "message": {"content": [use]}},
                  {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": "ok"}]}}]
    if limit:
        lines.append({"type": "rate_limit_event", "rate_limit_info": {"status": "rejected", "rateLimitType": "five_hour"}})
    lines.append({"type": "result", "is_error": False, "result": "answer", "num_turns": 1, "total_cost_usd": cost,
                  "usage": {"input_tokens": 115, "output_tokens": 7}})
    return "\n".join(json.dumps(x) for x in lines)


def put(out, pid, arm, **kw):
    f = out / "answers" / f"{pid}_{arm}.jsonl"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(stream(arm, **kw), encoding="utf-8")
    return f


def fake_calls(monkeypatch, make):
    """Replace claude: make(number of the call) gives its output. Returns the list of folders the calls ran in."""
    folders = []

    def run(cmd, cwd=None, **kw):
        folders.append(Path(cwd).name)

        class R:
            stdout, stderr = make(len(folders), Path(cwd).name.split("_")[1]).encode(), b""
        return R()

    monkeypatch.setattr(q.subprocess, "run", run)
    monkeypatch.setattr(q, "base_cmd", lambda *a, **k: ["claude"])
    return folders


def test_the_requests_follow_the_plan():
    assert len(native.PROMPTS) == 30 and len({p["target"] for p in native.PROMPTS}) == 30
    assert [p["lang"] for p in native.PROMPTS].count("tr") == 15
    for p in native.PROMPTS:
        names = [p["target"], *(a for a in p["accepted"] if a != "python")]  # a Python request must say Python
        text = p["text"].lower().replace("-", " ")
        assert not [n for n in names if re.search(rf"\b{re.escape(n.replace('-', ' '))}\b", text)]
        assert p["target"] not in p["accepted"]
    earlier = [json.loads(f.read_text(encoding="utf-8")) for f in (ROOT / "experiments").glob("phase[0-4]/*prompts*.json")]
    used = {p.get("target") for d in earlier for p in d.get("prompts", [])}
    assert len(earlier) >= 5 and not used & {p["target"] for p in native.PROMPTS}


def test_phase_4_keeps_its_own_settings():
    sys.path.insert(0, str(ROOT / "experiments" / "phase4"))
    import quality
    assert quality is not q and quality.ARMS == ("router", "none") and len(quality.PROMPTS) == 26
    assert quality.MAX_COST == 10.0 and q.MAX_COST == 21.0


def test_both_arms_run_back_to_back_and_take_turns_going_first():
    order = q.pair_order()
    assert len(order) == len(set(order)) == 60
    assert all(order[i][0] == order[i + 1][0] for i in range(0, 60, 2))
    assert [order[i][1] for i in range(0, 60, 2)].count("router") == 15


def test_the_scoring_covers_every_request():
    assert sorted(sum(q.criteria_groups(), [])) == sorted(native.BY_ID)
    assert len(q.score_order()) == 60


def test_an_accepted_twin_is_correct_in_both_arms(tmp_path):
    twin = native.BY_ID[PID]["accepted"][0]
    for arm in native.ARMS:
        r = native.answer_row(PID, arm, put(tmp_path, PID, arm, opened=[twin, "unrelated-skill", "code-review"]), NAMES)
        assert r["correct"] and not r["target_opened"]
        assert r["wrong"] == ["unrelated-skill"]  # Claude Code's own skills are not wrong picks
        assert r["first_context"] == 115 and r["claude_code"] == "2.1.400"
        assert native.setup_trouble(r, NAMES, "2.1.400") is None


@pytest.mark.parametrize("arm, kw, word", [
    ("router", {"hook": False}, "hook"), ("router", {"listed": ["unrelated-skill"]}, "lists"),
    ("native", {"listed": ["unrelated-skill"]}, "lists 1"), ("native", {"version": "2.2.0"}, "changed")])
def test_a_broken_setup_is_noticed(tmp_path, arm, kw, word):
    r = native.answer_row(PID, arm, put(tmp_path, PID, arm, **kw), NAMES)
    assert word in native.setup_trouble(r, NAMES, "2.1.400")


def test_a_bundled_skill_with_a_catalog_name_is_not_a_leak(tmp_path):
    names = NAMES | native.BUNDLED
    r = native.answer_row(PID, "router", put(tmp_path, PID, "router", listed=["debug"]), names)
    assert r["listed"] == 0 and native.setup_trouble(r, names, "2.1.400") is None
    r = native.answer_row(PID, "router", put(tmp_path, PID, "router", listed=["debug", "unrelated-skill"]), names)
    assert "lists" in native.setup_trouble(r, names, "2.1.400")
    r = native.answer_row(PID, "native", put(tmp_path, PID, "native", listed=sorted(names)), names)
    assert r["listed"] == len(names) and native.setup_trouble(r, names, "2.1.400") is None


@pytest.mark.parametrize("arm", native.ARMS)
def test_only_a_catalog_skill_that_fails_to_load_stops_the_trial(tmp_path, arm):
    r = native.answer_row(PID, arm, put(tmp_path, PID, arm), NAMES)
    assert native.setup_trouble({**r, "failed_loads": ["update-config"]}, NAMES, "2.1.400") is None
    assert "opened" in native.setup_trouble({**r, "failed_loads": ["unrelated-skill"]}, NAMES, "2.1.400")


def test_no_bundled_name_is_an_answer():
    assert not native.BUNDLED & {n for p in native.PROMPTS for n in (p["target"], *p["accepted"])}


@pytest.mark.parametrize("router, nat, decision", [(6, 0, "router better"), (5, 0, "unclear"), (0, 6, "router worse"),
                                                   (12, 4, "unclear"), (13, 3, "router better")])
def test_the_decision_rule(router, nat, decision):
    results = [(True, False)] * router + [(False, True)] * nat
    results += [(True, True)] * (30 - len(results))
    pairs = dict(zip(native.BY_ID, results))
    assert native.decide(pairs)["decision"] == decision
    pairs.popitem()
    assert native.decide(pairs)["decision"] == "incomplete"


def test_answers_resume_in_order(work, tmp_path, monkeypatch):
    order = q.pair_order()
    put(tmp_path, *order[0])
    folders = fake_calls(monkeypatch, lambda n, arm: stream(arm))
    native.run_answers(work, tmp_path, 2)
    assert folders == [f"project_{arm}" for _, arm in order[1:3]]


def test_an_expensive_answer_stops_the_run(work, tmp_path, monkeypatch, capsys):
    folders = fake_calls(monkeypatch, lambda n, arm: stream(arm, cost=1.1))
    native.run_answers(work, tmp_path, 5)
    assert len(folders) == 1 and "more than $1.0" in capsys.readouterr().out


def test_the_budget_is_never_passed(work, tmp_path, monkeypatch, capsys):
    put(tmp_path, *q.pair_order()[0], cost=20.7)
    fake_calls(monkeypatch, lambda n, arm: pytest.fail("no call may be made"))
    native.run_answers(work, tmp_path, 1)
    assert "budget" in capsys.readouterr().out


def test_a_spent_window_can_hit_the_same_call_more_than_twice(work, tmp_path, monkeypatch):
    fake_calls(monkeypatch, lambda n, arm: stream(arm, limit=n <= 3, cost=0.01))
    for _ in range(4):
        native.run_answers(work, tmp_path, 1)
    pid, arm = q.pair_order()[0]
    assert (tmp_path / "answers" / f"{pid}_{arm}.jsonl").exists()
    assert len(list((tmp_path / "answers").glob("window-*.failed"))) == 3
    assert q.spent(tmp_path) == pytest.approx(0.04)


def test_the_report(work, tmp_path):
    for p in native.PROMPTS:
        put(tmp_path, p["id"], "router", opened=[p["target"]])
        put(tmp_path, p["id"], "native", opened=["unrelated-skill"] if p["lang"] == "tr" else [p["target"]])
    res = native.report(work, tmp_path, tmp_path / "native.json")
    assert res["main"] == {"pairs": 30, "router_only": 15, "native_only": 0, "both": 15, "neither": 0,
                           "mcnemar_p": 0.0001, "decision": "router better"}
    assert res["arms"]["native"]["correct_by_language"] == {"tr": 0, "en": 15}
    assert res["arms"]["native"]["wrong_only"] == 15 and res["arms"]["router"]["mean_first_context"] == 115
    assert "blind_scoring_secondary" not in res and json.loads((tmp_path / "native.json").read_text(encoding="utf-8"))


def test_setup_gives_both_arms_the_same_skills(tmp_path, monkeypatch):
    library = tmp_path / "library"
    for n in NAMES:
        (library / n).mkdir(parents=True)
        (library / n / "SKILL.md").write_text(f"---\nname: {n}\ndescription: about {n}\n---\nbody\n", encoding="utf-8")
    index, _ = SkillIndex.build([library])
    index.save(tmp_path / "index.db")
    index.close()
    monkeypatch.setattr(q, "LIBRARY", native.rule_path(library))
    native.setup(tmp_path / "w", tmp_path / "index.db", ROOT / "src")
    assert native.catalog(tmp_path / "w") == NAMES
    allow = {a: json.loads((tmp_path / "w" / f"settings_{a}.json").read_text(encoding="utf-8")) for a in native.ARMS}
    assert allow["native"]["permissions"]["allow"] == allow["router"]["permissions"]["allow"][:1]
    assert "hooks" in allow["router"] and "hooks" not in allow["native"]
    with pytest.raises(SystemExit):  # never over an older run
        native.setup(tmp_path / "w", tmp_path / "index.db", ROOT / "src")
