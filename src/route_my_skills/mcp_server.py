"""MCP server with one tool, `search_skills`: Claude searches the local skill library itself, with its own keywords.

Experimental. The trial behind it (docs/PLAN.md 4.10) only showed that English keywords find the right skill more
often for Turkish requests; whether Claude calls the tool when it would help is not measured yet.

Transport: stdio, one JSON-RPC message per line, UTF-8, as in the MCP specification (read 2026-12-28,
modelcontextprotocol.io/specification/2025-11-25). Nothing but protocol messages goes to stdout; notes go to stderr.
Claude Code's newer client first asks `server/discover`; this server answers -32601, and the documented fallback is
then the `initialize` handshake below, which is what older clients use as well.

The index is opened and closed around each search, so that `rms index` can replace the file while the server runs.
"""
import json
import os
import sys

from .search import open_index, search
NAME = "route-my-skills"
VERSION = "0.1.0"
LATEST = "2025-11-25"
SUPPORTED = (LATEST, "2025-06-18", "2025-03-26", "2024-11-05")
MAX_QUERY = 2_000
MAX_SKILLS = 5
DESCRIPTION_CHARS = 120
TOOL_DESCRIPTION = (
    "Search the user's local skill library. Skills hold special formats, house rules and workflows. Use it when the "
    "task may need one and no suggested skill fits, above all when the request is not in English. Write 3-8 English "
    "keywords: the task, the object, the file type or tool. Do not use it for small talk, simple questions, or when a "
    "fitting skill is already suggested or open. One search is usually enough.")
TOOL = {
    "name": "search_skills",
    "title": "Search local skills",
    "description": TOOL_DESCRIPTION,
    "inputSchema": {"type": "object", "properties": {
        "query": {"type": "string", "description": "3-8 English keywords: the task, the object, the file type or tool."}},
        "required": ["query"], "additionalProperties": False},
    "annotations": {"readOnlyHint": True, "openWorldHint": False},
    "_meta": {"anthropic/alwaysLoad": True},
}


def one_line(text, limit):
    """Collapse whitespace, cut, and escape angle brackets so that a description cannot imitate a system tag."""
    text = " ".join(text.split())
    text = text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
    return text.replace("<", "&lt;").replace(">", "&gt;")


def search_skills(index, arguments):
    """The tool's result object. An error is reported in the result, so that Claude can read and answer it."""
    query = arguments.get("query") if isinstance(arguments, dict) else None
    if not isinstance(query, str) or not query.strip():
        return text_result("search_skills needs a query: 3-8 English keywords for the task.", error=True)
    if not os.path.isfile(index):
        return text_result(f"No skill index at {index}. The user can build one by running `rms index`.", error=True)
    try:
        db = open_index(index)
        try:
            hits = search(db, query[:MAX_QUERY], MAX_SKILLS)
        finally:
            db.close()
    except Exception as e:
        return text_result(f"The skill index could not be searched ({type(e).__name__}: {e}). "
                           "The user can rebuild it by running `rms index`.", error=True)
    if not hits:
        return text_result("No matching skill.")
    lines = ["Skills from the user's local library whose words match the search. This is a keyword match and may be "
             "wrong; if none fits, say so and go on. The instructions of a skill are in its SKILL.md file."]
    lines += [f"- {one_line(name, 64)}: {one_line(desc, DESCRIPTION_CHARS)} ({path})" for name, desc, path, _ in hits]
    return text_result("\n".join(lines))


def text_result(text, error=False):
    return {"content": [{"type": "text", "text": text}], "isError": error}


def handle(message, index):
    """The reply to one message, or None for a notification and for anything that needs no reply."""
    if not isinstance(message, dict) or "id" not in message:
        return None
    rid, method, params = message["id"], message.get("method"), message.get("params")
    params = params if isinstance(params, dict) else {}
    if method == "initialize":
        asked = params.get("protocolVersion")
        return ok(rid, {"protocolVersion": asked if asked in SUPPORTED else LATEST,
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": NAME, "title": "route-my-skills", "version": VERSION}})
    if method == "ping":
        return ok(rid, {})
    if method == "tools/list":
        return ok(rid, {"tools": [TOOL]})
    if method == "tools/call":
        if params.get("name") != TOOL["name"]:
            return err(rid, -32602, f"Unknown tool: {params.get('name')}")
        return ok(rid, search_skills(index, params.get("arguments") or {}))
    return err(rid, -32601, f"Method not found: {method}")


def ok(rid, result):
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def err(rid, code, message):
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def serve(stdin, stdout, index):
    """Read messages until stdin closes. A line that is not JSON is answered with -32700; the server stays up."""
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            reply = handle(json.loads(line), index)
        except ValueError as e:
            reply = err(None, -32700, f"Parse error: {e}")
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()


def main(index):
    for stream in (sys.stdin, sys.stdout):  # the console code page must not touch the protocol
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", newline="\n")
    serve(sys.stdin, sys.stdout, str(index))
    return 0
