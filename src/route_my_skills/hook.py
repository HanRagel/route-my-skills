"""UserPromptSubmit hook: add up to five possibly matching skills to the context of the message.

Input and output follow code.claude.com/docs/en/hooks (read 2026-12-28): a JSON object with `prompt` on stdin, and
`hookSpecificOutput.additionalContext` on stdout. Claude Code measures that string against a 10,000-character cap.

The hook never blocks a message. On an error, a missing or old index, or after DEADLINE seconds, it prints nothing
and exits with 0. It also stays silent for empty messages, for messages that start with "/", for messages
made only of words like "ok" or "devam et" (GO_ON), and for messages that Claude Code sends by itself where that can
be seen (see `request_text`).

Only what every message needs is imported here; the start of Python is most of the hook's time.
"""
import _thread
import json
import os
import re
import sys
import time

from .search import open_index, search
from .text import WORD_RE, looks_turkish, normalise

DEADLINE = 2.0  # seconds; the timeout in the settings entry is a second net, but Claude Code shows a notice for it
MAX_SKILLS = 5
MAX_CHARS = 2_000  # longer messages are searched by their two ends, where the request usually is; each word costs time
DESCRIPTION_CHARS = 120
HEAD = ("route-my-skills: skills from a local library that share words with this message. This is an automatic keyword "
        "match and may be wrong. If none fits the request, ignore this list. If one fits, its instructions are in the "
        "SKILL.md file at the path shown.")
# Added for a Turkish-looking message when the installer was run with --search, because the descriptions in the index
# are English and the keyword match misses more often there (docs/PLAN.md 4.10).
SEARCH_NOTE = ("The skill descriptions are in English. If none of the suggested skills fits and the task may need one, "
               "the search_skills tool can search again with English keywords.")

# "Go on" messages, in the form that `normalise` gives. A message is silenced only if all of its words are here; a short
# message with any other word ("pdf oluştur") is searched as usual.
GO_ON = frozenset(
    "evet tamam tamamdir olur peki aynen onay onayliyorum devam et edelim edebilirsin lutfen "
    "yes yep yeah ok okay sure continue proceed go on ahead please".split())

PASTE_MARK = re.compile(r"</?pasted_content\b[^>\n]*>")
IDE_BLOCK = re.compile(r"\s*<(ide_[a-z_]+)>.*?</\1>", re.S)  # VS Code can put the open file or selection first


def request_text(prompt):
    """The text to search, or "" when the hook must stay silent."""
    if not isinstance(prompt, str):
        return ""
    while True:
        block = IDE_BLOCK.match(prompt)
        if not block:
            break
        prompt = prompt[block.end():]
    text = PASTE_MARK.sub(" ", prompt).strip()
    # Reports of background agents and commands reach the hook as messages. The documented input has no field for
    # that, but their text starts with this tag. Scheduled tasks and other sessions' messages cannot be recognised.
    if text.startswith(("/", "<task-notification>")):
        return ""
    if len(text) > MAX_CHARS:
        text = text[: MAX_CHARS // 2] + " " + text[-(MAX_CHARS // 2):]
    return text


def only_go_on(text):
    words = WORD_RE.findall(normalise(text))
    return bool(words) and GO_ON.issuperset(words)


def one_line(text, limit):
    """Collapse whitespace, cut, and escape angle brackets so that a description cannot imitate a system tag."""
    text = " ".join(text.split())
    text = text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
    return text.replace("<", "&lt;").replace(">", "&gt;")


def suggestion(hits):
    return "\n".join([HEAD] + [f"- {one_line(name, 64)}: {one_line(desc, DESCRIPTION_CHARS)} ({path})"
                               for name, desc, path, _ in hits])


def respond(raw, index, search_note=False):
    """(text searched, hits, JSON output) for the hook's stdin; the output is "" when there is nothing to add."""
    text = request_text(json.loads(raw).get("prompt"))
    if not text or only_go_on(text) or not os.path.isfile(index):
        return text, [], ""
    db = open_index(index)
    try:
        hits = search(db, text, MAX_SKILLS)
    finally:
        db.close()
    note = SEARCH_NOTE if search_note and looks_turkish(text) else ""
    if not hits and not note:
        return text, [], ""
    context = "\n\n".join(part for part in (suggestion(hits) if hits else "", note) if part)
    # ASCII-only JSON, so the console code page does not matter
    return text, hits, json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                          "additionalContext": context}})


def write_log(path, start, text, hits, error=None):
    row = {"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "ms_without_python_start": round(1000 * (time.perf_counter() - start), 1),
           "request": text, "suggestions": [{"name": n, "path": p, "score": round(s, 3)} for n, _, p, s in hits]}
    if error:
        row["error"] = error
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _give_up():
    time.sleep(DEADLINE)
    os._exit(0)


def main(args):
    """args: the index, then any of `--search` (the note above) and a log file, in any order."""
    start = time.perf_counter()
    _thread.start_new_thread(_give_up, ())
    flags = args[1:]
    log = next((a for a in flags if not a.startswith("--")), None)
    text, hits, out, error = "", [], "", None
    try:
        text, hits, out = respond(sys.stdin.buffer.read(), args[0], "--search" in flags)
        if out:
            sys.stdout.write(out)
            sys.stdout.flush()
    except Exception as e:
        error = f"{type(e).__name__}: {e}"
    if log and (text or error):  # the log is off unless the installer was run with --log
        write_log(log, start, text, hits, error)
