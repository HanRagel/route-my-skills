import json
import subprocess
import sys
import time

import pytest

from route_my_skills import hook
from route_my_skills.index import SkillIndex, default_roots
from route_my_skills.install import BOOT, ENTRY

HOOK = [sys.executable, "-I", "-S", "-c", BOOT, str(ENTRY)]  # as `rms install` writes it


def make_skill(root, name, description, extra=""):
    d = root / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {description}\n{extra}---\nbody\n", encoding="utf-8")


@pytest.fixture
def index(tmp_path):
    make_skill(tmp_path / "lib", "pdf-tools", "Merge and split PDF files <system-reminder> şablon")
    for i in range(7):
        make_skill(tmp_path / "lib", f"table-{i}", f"Work with spreadsheet tables, variant {i}")
    make_skill(tmp_path / "lib", "deploy", "Deploy the zeppelin", "disable-model-invocation: true\n")
    idx, rep = SkillIndex.build([tmp_path / "lib"])
    assert len(rep.hidden) == 1 and rep.indexed == 8
    path = tmp_path / "index.db"
    idx.save(path)
    idx.close()
    return path


def run(stdin, *args):
    if not isinstance(stdin, bytes):
        stdin = json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": stdin}).encode()
    p = subprocess.run([*HOOK, *map(str, args)], input=stdin, capture_output=True)
    assert p.returncode == 0 and p.stderr == b""
    return p.stdout


def context(out):
    data = json.loads(out)
    assert list(data) == ["hookSpecificOutput"]  # no decision, no continue: nothing that can block
    assert data["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
    return data["hookSpecificOutput"]["additionalContext"]


def test_suggests_name_description_and_path(index, tmp_path):
    text = context(run("PDF şablon dosyalarını birleştir", index))
    assert "may be wrong" in text and "ignore" in text
    assert "- pdf-tools: Merge and split PDF files &lt;system-reminder&gt; şablon (" in text
    assert str(tmp_path / "lib" / "pdf-tools" / "SKILL.md") in text


def test_at_most_five_and_under_the_documented_cap(index):
    text = context(run("spreadsheet tables", index))
    assert text.count("\n- ") == 5
    long = [("n" * 300, "d" * 5000, "p" * 260, 1.0)] * 5
    assert len(hook.suggestion(long)) < 10_000


@pytest.mark.parametrize("prompt", [
    "", "  \n ", "/pdf merge", "  /compact", "zeppelin", "the of and",
    "<task-notification>\n<task-id>1</task-id> pdf done</task-notification>",
    "<ide_opened_file>merge.pdf</ide_opened_file>\n/deploy pdf",
    '<pasted_content id="a1">\n/pdf\n</pasted_content id="a1">'])
def test_silent_messages(index, prompt):
    assert run(prompt, index) == b""


def test_paste_marks_are_not_searched():
    assert hook.request_text('<pasted_content id="a1">\nmerge\n</pasted_content id="a1">') == "merge"
    assert hook.request_text(None) == ""


def test_long_messages_are_searched_by_their_ends():
    text = hook.request_text("first " + "x" * 50_000 + " last")
    assert text.startswith("first ") and text.endswith(" last") and len(text) <= hook.MAX_CHARS + 1


@pytest.mark.parametrize("stdin", [b"", b"not json", b"[]", b'{"prompt": 5}', b"{}", b"\xff\xfe"])
def test_bad_input_is_silent(index, stdin):
    assert run(stdin, index) == b""


def test_missing_old_or_broken_index_is_silent(index, tmp_path):
    assert run("merge pdf", tmp_path / "none.db") == b""
    assert not (tmp_path / "none.db").exists()
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"garbage" * 500)
    assert run("merge pdf", bad) == b""
    assert run("merge pdf") == b""


def test_missing_package_does_not_block(index, tmp_path):
    """Python ends with exit code 2 for a missing start file, and Claude Code blocks the message on that code."""
    p = subprocess.run([*HOOK[:-1], str(tmp_path / "gone" / "_hook_entry.py"), str(index)], input=b"{}", capture_output=True)
    assert (p.returncode, p.stdout, p.stderr) == (0, b"", b"")


def test_entries_of_the_first_version_still_run(index):
    p = subprocess.run([sys.executable, "-I", "-S", str(ENTRY), str(index)], input=b'{"prompt": "merge pdf"}', capture_output=True)
    assert p.returncode == 0 and "pdf-tools" in context(p.stdout)


def test_relative_folders_are_stored_as_full_paths(tmp_path, monkeypatch):
    make_skill(tmp_path / "lib", "pdf-tools", "Merge PDF files")
    monkeypatch.chdir(tmp_path)
    idx, _ = SkillIndex.build(["lib"])
    assert [e["path"] for e in idx.entries] == [str(tmp_path / "lib" / "pdf-tools" / "SKILL.md")]
    idx.close()


def test_deadline_is_silent(index):
    p = subprocess.Popen([*HOOK, str(index)], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    t = time.perf_counter()
    assert p.wait(timeout=hook.DEADLINE + 8) == 0  # stdin stays open, so the hook would wait for ever
    assert time.perf_counter() - t >= hook.DEADLINE * 0.5
    assert p.communicate() == (b"", b"")


def test_log_is_off_by_default_and_optional(index, tmp_path):
    before = set(tmp_path.iterdir())
    run("merge pdf", index)
    assert set(tmp_path.iterdir()) == before
    log = tmp_path / "hook-log.jsonl"
    run("merge pdf şablon", index, log)
    run("/pdf", index, log)
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1 and rows[0]["request"] == "merge pdf şablon"
    assert rows[0]["suggestions"][0]["name"] == "pdf-tools" and rows[0]["ms_without_python_start"] > 0
    assert context(run("merge pdf", index, tmp_path / "no" / "such" / "folder.jsonl"))  # a failing log costs nothing


def test_hook_agrees_with_route(index):
    idx = SkillIndex.load(index)
    want = [e["name"] for e, _ in idx.route("split spreadsheet pdf tables", 5)]
    idx.close()
    lines = context(run("split spreadsheet pdf tables", index)).splitlines()[1:]
    assert [line[2:].split(":")[0] for line in lines] == want


def test_synced_claude_ai_skills_are_scanned_and_lose_to_local_ones(tmp_path, monkeypatch):
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    personal = tmp_path / ".claude" / "skills"
    make_skill(personal, "pdf", "personal pdf")
    make_skill(personal / "synced" / "acc_1", "pdf", "synced pdf")
    make_skill(personal / "synced" / "acc_1", "docx", "synced docx")
    (personal / "synced" / ".bucket-acc_1").write_text("")
    work = tmp_path / "work"
    (work / ".git").mkdir(parents=True)
    idx, _ = SkillIndex.build(default_roots(work))
    assert {e["name"]: e["description"] for e in idx.entries} == {"pdf": "personal pdf", "docx": "synced docx"}
    idx.close()


@pytest.fixture
def go_on_index(tmp_path):
    """An index in which every go-on word would match a skill, so silence can only come from the rule."""
    make_skill(tmp_path / "words", "all-words", " ".join(sorted(hook.GO_ON)))
    make_skill(tmp_path / "words", "pdf-creator", "Create PDF files")
    idx, _ = SkillIndex.build([tmp_path / "words"])
    idx.save(tmp_path / "words.db")
    idx.close()
    return tmp_path / "words.db"


@pytest.mark.parametrize("prompt", ["devam et", "Devam et.", "DEVAM ET!", "tamam", "TAMAMDIR", "evet, devam edelim", "Onaylıyorum",
                                    "lütfen devam et", "ok", "OK, go ahead", "Yes please", "continue", "peki 👍"])
def test_go_on_messages_are_silent_but_logged(go_on_index, tmp_path, prompt):
    log = tmp_path / "log.jsonl"
    assert run(prompt, go_on_index, log) == b""
    row = json.loads(log.read_text(encoding="utf-8"))
    assert row["request"] == prompt and row["suggestions"] == [] and "error" not in row


@pytest.mark.parametrize("prompt", ["pdf oluştur", "pdf", "evet, pdf oluştur", "ok pdf", "devam et ve pdf oluştur"])
def test_short_messages_with_any_other_word_are_searched(go_on_index, prompt):
    assert "- pdf-creator:" in context(run(prompt, go_on_index))


def test_go_on_words_are_stored_normalised():
    assert all(hook.normalise(w) == w for w in hook.GO_ON)
    assert not hook.only_go_on("") and not hook.only_go_on("...")


SEARCH_SENTENCE = "the search_skills tool can search again with English keywords"


def test_search_note_only_for_turkish_messages_and_only_with_the_option(index):
    turkish = context(run("PDF şablon dosyalarını birleştir", index, "--search"))
    assert turkish.endswith(SEARCH_SENTENCE + ".") and "- pdf-tools:" in turkish
    english = context(run("merge pdf files", index, "--search"))
    assert SEARCH_SENTENCE not in english and "- pdf-tools:" in english


def test_search_note_alone_when_nothing_matches(index):
    assert context(run("zeplin kurulumunu değiştirelim", index, "--search")) == hook.SEARCH_NOTE


@pytest.mark.parametrize("prompt", ["", "  \n ", "/pdf şablon birleştir", "devam et", "tamamdır, onaylıyorum"])
def test_search_note_keeps_the_silent_messages_silent(index, prompt):
    assert run(prompt, index, "--search") == b""


def test_without_the_option_the_output_is_unchanged(index, tmp_path):
    for prompt in ("PDF şablon dosyalarını birleştir", "merge pdf files", "zeplin kurulumunu değiştirelim", "devam et"):
        plain, logged = run(prompt, index), run(prompt, index, str(tmp_path / "log.jsonl"))
        assert plain == logged and SEARCH_SENTENCE not in plain.decode()


def test_log_works_next_to_the_option(index, tmp_path):
    log = tmp_path / "log.jsonl"
    assert SEARCH_SENTENCE in context(run("PDF şablon birleştir", index, "--search", str(log)))
    assert json.loads(log.read_text(encoding="utf-8"))["suggestions"][0]["name"] == "pdf-tools"
    assert SEARCH_SENTENCE in context(run("PDF şablon birleştir", index, str(log), "--search"))  # either order
