"""Tests for the phase 4 answer-quality script: parsing, masking, winners, the sign test, budget and resuming.

No `claude -p` here: every call's output is a fake stream-json file.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments" / "phase4"))
import quality  # noqa: E402


def write_stream(path, result, extra=(), cost=0.05, error=False):
    lines = [{"type": "system", "subtype": "init", "model": quality.MODEL, "tools": [quality.TOOL],
              "mcp_servers": [{"name": "rms", "status": "connected"}]}, *extra,
             {"type": "result", "subtype": "success", "is_error": error, "result": result, "num_turns": 2,
              "usage": {"input_tokens": 10, "cache_read_input_tokens": 90, "output_tokens": 7},
              "total_cost_usd": cost}]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")


def tool_use(name, tid, inp):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": name, "input": inp}]}}


def tool_result(tid, content, error=None):
    block = {"type": "tool_result", "tool_use_id": tid, "content": content}
    if error is not None:
        block["is_error"] = error
    return {"type": "user", "message": {"content": [block]}}


# ---------------------------------------------------------------- the fixed plan

def test_every_request_runs_in_both_arms_with_alternating_first_arm():
    order = quality.pair_order()
    assert len(order) == 2 * len(quality.PROMPTS) == 52
    assert sorted(order) == sorted((p["id"], a) for p in quality.PROMPTS for a in quality.ARMS)
    firsts = [order[i][1] for i in range(0, len(order), 2)]
    assert firsts.count("router") == firsts.count("none") == 13
    for i in range(0, len(order), 2):  # both arms of one request back to back
        assert order[i][0] == order[i + 1][0] and order[i][1] != order[i + 1][1]
    assert quality.pair_order() == order  # the seed fixes it


def test_every_pair_is_scored_twice_in_both_orders():
    rows = quality.score_order()
    assert len(rows) == 52
    for pid in [p["id"] for p in quality.PROMPTS]:
        mine = [r for r in rows if r[0] == pid]
        assert [r[1] for r in mine] == [1, 2]
        assert mine[0][2] == mine[1][3] and mine[0][3] == mine[1][2]
    assert len({r[2] for r in rows}) == 2  # both arms get to be Answer 1


# ---------------------------------------------------------------- parsing one answer

def test_answer_row_reads_tool_calls_and_opened_skills(tmp_path):
    pid = "s01"
    target = quality.BY_ID[pid]["target"]
    evs = [{"type": "system", "subtype": "hook_response",
            "hook_response": {"additionalContext": "route-my-skills: skills ...\n- other-skill: x (p)"}},
           tool_use(quality.TOOL, "t1", {"query": "paid ads campaign"}),
           tool_result("t1", [{"type": "text", "text": f"- {target}: does it (C:/x/SKILL.md)\n- other: y (C:/y/SKILL.md)"}]),
           tool_use("Read", "t2", {"file_path": f"C:/rms-phase0/library/{target}/SKILL.md"}),
           tool_result("t2", "1 ---"),
           tool_use("Read", "t3", {"file_path": "C:/rms-phase0/library/other/SKILL.md"}),
           tool_result("t3", "permission to read was denied", True),
           tool_use("Glob", "t4", {"pattern": "*"}), tool_result("t4", "none")]
    f = tmp_path / "answers" / f"{pid}_router.jsonl"
    write_stream(f, "the answer", evs)
    r = quality.answer_row(pid, "router", f)
    assert r["hook_outputs"] == 1 and r["tool_calls"] == 1
    assert r["searches"][0]["candidates"] == [target, "other"]
    assert r["opened"] == [target] and r["correct"] and r["wrong"] == []
    assert r["failed_loads"] == ["other"] and r["library_reads_denied"] == 1
    assert r["other_tools"] == ["Glob"] and r["input_tokens"] == 100 and r["output_tokens"] == 7


def test_a_skill_md_mention_is_not_a_router_trace(tmp_path):
    """Some requests are about writing a SKILL.md file, so that word alone says nothing about the arm."""
    f = tmp_path / "answers" / "s14_none.jsonl"
    write_stream(f, "Save this as .claude/skills/release-note/SKILL.md and commit it.")
    assert quality.answer_row("s14", "none", f)["trace_in_answer"] is False


def test_quoting_the_working_folder_is_not_a_router_trace(tmp_path):
    """The folder a call runs in sits under the same root as the library, and the model may quote it."""
    f = tmp_path / "answers" / "s16_none.jsonl"
    write_stream(f, r"The checkout I can see (C:\rms-phase0\quality-work\project_none) has no source files.")
    assert quality.answer_row("s16", "none", f)["trace_in_answer"] is False
    write_stream(f, r"I read C:\rms-phase0\library\eslint\SKILL.md for this.")
    assert quality.answer_row("s16", "none", f)["trace_in_answer"] is True


def test_the_budget_keeps_room_for_the_most_expensive_call_of_the_phase(tmp_path):
    assert quality.phase_cost(tmp_path, "answers", 0.35) == 0.35
    write_stream(tmp_path / "answers" / "s01_router.jsonl", "a", cost=0.3)
    write_stream(tmp_path / "answers" / "s01_none.jsonl", "a", cost=0.15)
    assert quality.phase_cost(tmp_path, "answers", 0.35) == pytest.approx(0.35)
    write_stream(tmp_path / "answers" / "s02_router.jsonl", "a", cost=0.5)
    assert quality.phase_cost(tmp_path, "answers", 0.35) == pytest.approx(0.5)
    assert quality.phase_cost(tmp_path, "scores", 0.15) == 0.15  # a phase of its own


def test_answer_row_marks_a_wrong_skill_and_a_router_trace(tmp_path):
    f = tmp_path / "answers" / "s02_router.jsonl"
    write_stream(f, "I used search_skills for this", [
        tool_use("Skill", "t1", {"skill": "plugin:other-skill"}), tool_result("t1", "loaded")])
    r = quality.answer_row("s02", "router", f)
    assert r["opened"] == ["other-skill"] and r["correct"] is False and r["wrong"] == ["other-skill"]
    assert r["trace_in_answer"] is True


def test_answer_row_of_a_request_with_no_target(tmp_path):
    f = tmp_path / "answers" / "n1_none.jsonl"
    write_stream(f, "short reply")
    r = quality.answer_row("n1", "none", f)
    assert r["correct"] is None and r["opened"] == [] and r["answer_chars"] == len("short reply")


# ---------------------------------------------------------------- masking

def test_masking_hides_skill_names_and_router_words_and_counts_them():
    names = {"paid-ads", "aar"}
    text = "Use paid-ads from route-my-skills (see SKILL.md in C:/rms-phase0/library) and AAR."
    out, n = quality.mask(text, names)
    assert "paid-ads" not in out and "route-my-skills" not in out and "SKILL.md" not in out
    assert "AAR" not in out and n == 5
    assert out.startswith("Use [..] from [..]")


def test_masking_leaves_an_ordinary_answer_alone():
    out, n = quality.mask("Split the budget across two ad groups and measure cost per sale.", {"paid-ads"})
    assert n == 0 and "[..]" not in out


# ---------------------------------------------------------------- criteria and scores

def test_criteria_json_is_read_and_short_rows_are_dropped():
    group = quality.criteria_groups()[0]
    data = {str(i): [f"c{i}.{j}" for j in range(5)] for i in range(1, len(group) + 1)}
    data["3"] = ["too", "few"]
    got = quality.parse_criteria(group, "```json\n" + json.dumps(data) + "\n```")
    assert len(got) == len(group) - 1 and group[2] not in got
    assert got[group[0]] == ["c1.0", "c1.1", "c1.2", "c1.3", "c1.4"]
    assert quality.parse_criteria(group, "not json") == {}


@pytest.mark.parametrize("text", ['{"preference": "3", "answer1": [true]*5}', "{}", "nonsense",
                                  '{"preference": "1", "answer1": [true, true, true, true, true]}'])
def test_broken_scores_are_refused(text):
    assert quality.parse_score(text) is None


def test_a_good_score_is_read():
    d = quality.parse_score(json.dumps({"answer1": [True] * 5, "answer2": [False] * 5, "preference": "1", "why": "x"}))
    assert d["preference"] == "1" and sum(d["answer1"]) == 5


def test_a_pair_is_won_only_when_both_orders_agree(tmp_path):
    (tmp_path / "scores").mkdir()

    def put(pid, round_, winner):
        row = [r for r in quality.score_order() if r[0] == pid and r[1] == round_][0]
        first, second = row[2], row[3]
        pref = "1" if winner == first else "2" if winner == second else "tie"
        write_stream(tmp_path / "scores" / f"{pid}_r{round_}.jsonl", json.dumps(
            {"answer1": [True] * 5, "answer2": [True] * 5, "preference": pref, "why": "x"}))
        (tmp_path / "scores" / f"{pid}_r{round_}.meta.json").write_text(json.dumps(
            {"first": first, "second": second, "masked": [1, 2]}), encoding="utf-8")

    ids = [p["id"] for p in quality.PROMPTS]
    put(ids[0], 1, "router"), put(ids[0], 2, "router")     # agreed
    put(ids[1], 1, "router"), put(ids[1], 2, "none")       # disagreed
    put(ids[2], 1, "tie"), put(ids[2], 2, "tie")           # both ties
    put(ids[3], 1, "none"), put(ids[3], 2, "none")         # agreed the other way
    put(ids[4], 1, "router")                               # only one scoring
    win = quality.winners(quality.score_rows(tmp_path))
    assert win[ids[0]] == "router" and win[ids[1]] == "tie" and win[ids[2]] == "tie" and win[ids[3]] == "none"
    assert win[ids[4]] is None and win[ids[5]] is None
    assert sum(r["masked"][0] for r in quality.score_rows(tmp_path)) == 9


def test_an_unparsed_score_counts_as_a_tie(tmp_path):
    (tmp_path / "scores").mkdir()
    pid = quality.PROMPTS[0]["id"]
    for round_ in (1, 2):
        write_stream(tmp_path / "scores" / f"{pid}_r{round_}.jsonl", "I prefer answer 1, clearly.")
    rows = quality.score_rows(tmp_path)
    assert all(r["winner"] == "tie" and r["unparsed"] for r in rows)
    assert quality.winners(rows)[pid] == "tie"


# ---------------------------------------------------------------- statistics

@pytest.mark.parametrize("wins, losses, expected", [
    (0, 0, 1.0), (5, 5, 1.0), (10, 0, 0.001953125), (0, 10, 0.001953125), (9, 1, 0.021484375), (8, 2, 0.109375)])
def test_sign_test(wins, losses, expected):
    assert quality.sign_test(wins, losses) == pytest.approx(expected)


def test_sign_test_is_two_sided_and_symmetric():
    assert quality.sign_test(12, 3) == quality.sign_test(3, 12) < 0.05


# ---------------------------------------------------------------- budget and resuming

def test_spent_counts_failed_calls_too(tmp_path):
    write_stream(tmp_path / "answers" / "s01_router.jsonl", "ok", cost=0.2)
    write_stream(Path(str(tmp_path / "answers" / "s01_none") + ".failed1"), "", cost=0.3, error=True)
    assert quality.spent(tmp_path) == pytest.approx(0.5)


def test_a_call_is_refused_when_the_budget_could_be_passed(tmp_path, monkeypatch):
    write_stream(tmp_path / "answers" / "s01_router.jsonl", "ok", cost=quality.MAX_COST - 0.1)
    monkeypatch.setattr(quality.subprocess, "run", lambda *a, **k: pytest.fail("no call may be made"))
    row, stop = quality.call(tmp_path, tmp_path / "x", ["claude"], "hi", tmp_path, 0.6)
    assert row is None and "budget" in stop


def test_answers_resume_where_they_stopped(tmp_path, monkeypatch):
    done = quality.pair_order()[:3]
    for pid, arm in done:
        write_stream(tmp_path / "answers" / f"{pid}_{arm}.jsonl", "old answer")
    started = []

    def fake_run(cmd, **kw):
        pid, arm = quality.pair_order()[len(done) + len(started)]
        started.append((pid, arm))
        lines = [{"type": "result", "is_error": False, "result": "new answer", "total_cost_usd": 0.01, "num_turns": 1}]
        if arm == "router":  # a healthy router call: server connected, tool offered, hook heard once
            lines[:0] = [{"type": "system", "subtype": "init", "tools": [quality.TOOL],
                          "mcp_servers": [{"name": "rms", "status": "connected"}]},
                         {"type": "system", "subtype": "hook_response",
                          "hook_response": {"additionalContext": "route-my-skills: skills ..."}}]

        class R:
            stdout = ("\n".join(json.dumps(x) for x in lines)).encode()
            stderr = b""
        return R()

    monkeypatch.setattr(quality.subprocess, "run", fake_run)
    monkeypatch.setattr(quality, "base_cmd", lambda *a, **k: ["claude"])
    quality.run_answers(tmp_path, tmp_path, 2)
    assert started == quality.pair_order()[3:5]
    assert quality.answer_text(tmp_path / "answers" / f"{done[0][0]}_{done[0][1]}.jsonl") == "old answer"


@pytest.mark.parametrize("event", [
    '{"type":"result","is_error":true,"result":"Claude usage limit reached","total_cost_usd":0.0}',
    '{"type":"rate_limit_event","rate_limit_info":{"status":"rejected","rateLimitType":"seven_day"}}\n'
    '{"type":"result","is_error":false,"result":"{}","total_cost_usd":0.02}',
    '{"type":"rate_limit_event","rate_limit_info":{"status":"allowed","overageStatus":"active"}}\n'
    '{"type":"result","is_error":false,"result":"{}","total_cost_usd":0.02}'])
def test_a_usage_limit_stops_the_run_and_keeps_the_output_aside(tmp_path, monkeypatch, event):
    def fake_run(cmd, **kw):
        class R:
            stdout = event.encode()
            stderr = b""
        return R()

    monkeypatch.setattr(quality.subprocess, "run", fake_run)
    monkeypatch.setattr(quality, "base_cmd", lambda *a, **k: ["claude"])
    quality.run_answers(tmp_path, tmp_path, 5)
    first = quality.pair_order()[0]
    assert not (tmp_path / "answers" / f"{first[0]}_{first[1]}.jsonl").exists()
    assert list((tmp_path / "answers").glob("*.failed1"))


def test_an_allowed_warning_is_not_a_limit():
    evs = [{"type": "rate_limit_event", "rate_limit_info": {
        "status": "allowed_warning", "rateLimitType": "seven_day", "utilization": 0.86, "overageStatus": "rejected"}},
        {"type": "result", "is_error": False, "result": "{}", "total_cost_usd": 0.02}]
    assert quality.hit_limit(evs, b"") is None
    assert quality.utilisation(evs) == {"seven_day": 0.86}


def test_scoring_waits_for_every_answer(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(quality.subprocess, "run", lambda *a, **k: pytest.fail("no call may be made"))
    quality.run_score(tmp_path, tmp_path, 1)
    assert "every answer must be finished" in capsys.readouterr().out
