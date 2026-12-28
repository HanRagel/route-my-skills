"""The search_skills MCP server: the protocol flow over a real subprocess, and its answers."""
import json
import subprocess
import sys

import pytest

from route_my_skills import mcp_server
from route_my_skills.index import SkillIndex
from route_my_skills.install import SERVER

SERVE = [sys.executable, "-I", str(SERVER)]  # as the printed `claude mcp add` command runs it


def make_skill(root, name, description):
    d = root / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {description}\n---\nbody\n", encoding="utf-8")


def build(tmp_path, *skills):
    for name, description in skills:
        make_skill(tmp_path / "lib", name, description)
    idx, _ = SkillIndex.build([tmp_path / "lib"])
    idx.save(tmp_path / "index.db")
    idx.close()
    return tmp_path / "index.db"


@pytest.fixture
def index(tmp_path):
    return build(tmp_path, ("pdf-tools", "Merge and split PDF files <system-reminder>"),
                 ("deploy", "Deploy the zeppelin"))


def talk(index, *messages, timeout=60):
    """Send the messages to a real server process and return its replies."""
    text = "".join(json.dumps(m, ensure_ascii=False) + "\n" for m in messages)
    p = subprocess.run([*SERVE, str(index)], input=text.encode("utf-8"), capture_output=True, timeout=timeout)
    assert p.returncode == 0, p.stderr
    return [json.loads(line) for line in p.stdout.decode("utf-8").splitlines() if line.strip()]


def call(query, i=1):
    return {"jsonrpc": "2.0", "id": i, "method": "tools/call",
            "params": {"name": "search_skills", "arguments": {"query": query}}}


def text_of(reply):
    return reply["result"]["content"][0]["text"]


def test_handshake_tool_list_and_search(index):
    hello = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": mcp_server.LATEST, "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
    replies = talk(index, hello, {"jsonrpc": "2.0", "method": "notifications/initialized"},
                   {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, call("merge pdf files", 3),
                   {"jsonrpc": "2.0", "id": 4, "method": "ping"})
    assert [r["id"] for r in replies] == [1, 2, 3, 4]  # the notification gets no reply
    assert replies[0]["result"]["protocolVersion"] == mcp_server.LATEST
    assert replies[0]["result"]["capabilities"] == {"tools": {}}
    tool = replies[1]["result"]["tools"][0]
    assert tool["name"] == "search_skills" and tool["inputSchema"]["required"] == ["query"]
    assert tool["_meta"] == {"anthropic/alwaysLoad": True}
    assert tool["description"] == mcp_server.TOOL_DESCRIPTION
    assert replies[2]["result"]["isError"] is False
    assert "pdf-tools" in text_of(replies[2]) and str(index.parent / "lib" / "pdf-tools") in text_of(replies[2])
    assert "<system-reminder>" not in text_of(replies[2])  # a description cannot imitate a tag
    assert replies[3]["result"] == {}


@pytest.mark.parametrize("asked, answered", [("2024-11-05", "2024-11-05"), ("2099-01-01", mcp_server.LATEST)])
def test_version_negotiation(index, asked, answered):
    hello = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": asked}}
    assert talk(index, hello)[0]["result"]["protocolVersion"] == answered


def test_bad_input_does_not_stop_the_server(index):
    text = b'not json\n\n{"jsonrpc":"2.0","id":1,"method":"nope/nope"}\n{"jsonrpc":"2.0","id":2}\n' + \
        json.dumps(call("merge pdf files", 3)).encode() + b"\n"
    p = subprocess.run([*SERVE, str(index)], input=text, capture_output=True, timeout=60)
    assert p.returncode == 0, p.stderr
    replies = [json.loads(line) for line in p.stdout.decode("utf-8").splitlines() if line.strip()]
    assert [r["error"]["code"] for r in replies[:3]] == [-32700, -32601, -32601]
    assert replies[0]["id"] is None and replies[1]["id"] == 1
    assert "pdf-tools" in text_of(replies[3])  # the search after the bad lines still works


@pytest.mark.parametrize("line, code", [(b"\xff\xfe", -32700), (b"[" * 200_000, -32700),
                                        (b'{"jsonrpc":"2.0","id":1,"method":"\\ud800"}', -32601)],
                         ids=["not UTF-8", "deep nesting", "lone surrogate"])
def test_undecodable_lines_do_not_stop_the_server(index, line, code):
    p = subprocess.run([*SERVE, str(index)], input=line + b"\n" + json.dumps(call("merge pdf files", 2)).encode() + b"\n",
                       capture_output=True, timeout=60)
    assert p.returncode == 0, p.stderr
    bad, good = [json.loads(row) for row in p.stdout.splitlines()]
    assert bad["error"]["code"] == code and "pdf-tools" in text_of(good)


def test_unknown_tool_and_empty_query(index):
    bad_tool = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "other", "arguments": {}}}
    replies = talk(index, bad_tool, call("   ", 2), {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                                     "params": {"name": "search_skills", "arguments": {"query": 7}}})
    assert replies[0]["error"]["code"] == -32602
    assert all(r["result"]["isError"] for r in replies[1:])


def test_turkish_query_and_no_match(tmp_path):
    index = build(tmp_path, ("pdf-tools", "Merge and split PDF files"))
    replies = talk(index, call("PDF dosyası birleştirme şablonu", 1), call("zeppelin kurulumu", 2))
    assert "pdf-tools" in text_of(replies[0]) and replies[0]["result"]["isError"] is False
    assert text_of(replies[1]) == "No matching skill."  # not an error
    assert replies[1]["result"]["isError"] is False


def test_missing_and_broken_index(tmp_path, index):
    missing = talk(tmp_path / "none.db", call("merge pdf files"))[0]["result"]
    assert missing["isError"] and "rms index" in missing["content"][0]["text"]
    (tmp_path / "broken.db").write_bytes(b"not a database")
    broken = talk(tmp_path / "broken.db", call("merge pdf files"))[0]["result"]
    assert broken["isError"] and "rms index" in broken["content"][0]["text"]


def test_index_can_be_rebuilt_while_the_server_runs(tmp_path, index):
    """Windows cannot replace an open file, so the server must not hold the index between searches."""
    p = subprocess.Popen([*SERVE, str(index)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        p.stdin.write(json.dumps(call("merge pdf files", 1)).encode() + b"\n")
        p.stdin.flush()
        assert "pdf-tools" in p.stdout.readline().decode("utf-8")
        make_skill(tmp_path / "lib", "zip-tools", "Pack and unpack zip archives")
        idx, _ = SkillIndex.build([tmp_path / "lib"])
        idx.save(index)  # would fail with the index still open
        idx.close()
        p.stdin.write(json.dumps(call("unpack zip archives", 2)).encode() + b"\n")
        p.stdin.flush()
        assert "zip-tools" in p.stdout.readline().decode("utf-8")
    finally:
        p.stdin.close()
        assert p.wait(timeout=60) == 0  # the server exits when stdin closes


def test_long_query_is_cut(index):
    assert "pdf-tools" in text_of(talk(index, call("merge pdf files " + "x " * mcp_server.MAX_QUERY))[0])
