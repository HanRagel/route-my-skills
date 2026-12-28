import json
import subprocess

import pytest

from route_my_skills import install
from route_my_skills.cli import main

OTHER = {"type": "command", "command": "other"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def project(tmp_path):
    (tmp_path / "p" / ".claude").mkdir(parents=True)
    return tmp_path / "p"


def rms(tmp_path, *args):
    return main(["--index", str(tmp_path / "index.db"), *args])


def test_install_and_uninstall_keep_everything_else(tmp_path, project):
    path = project / ".claude" / "settings.local.json"
    before = {"permissions": {"allow": ["Read(ş)"]}, "hooks": {"UserPromptSubmit": [{"hooks": [OTHER]}], "Stop": []}}
    original = json.dumps(before, ensure_ascii=False).encode("utf-8")
    path.write_bytes(original)
    assert rms(tmp_path, "install", "--project", str(project)) == 0
    after = read(path)
    assert after["permissions"] == before["permissions"] and after["hooks"]["Stop"] == []
    groups = after["hooks"]["UserPromptSubmit"]
    assert groups[0] == {"hooks": [OTHER]} and len(groups) == 2
    ours = groups[1]["hooks"][0]
    assert ours["args"][:2] == ["-I", "-S"] and len(ours["args"]) == 4 and "matcher" not in groups[1]
    backups = list(path.parent.glob("*.rms-backup-*"))
    assert len(backups) == 1 and backups[0].read_bytes() == original

    assert rms(tmp_path, "install", "--project", str(project)) == 0  # again: no change, no new backup
    assert read(path) == after and len(list(path.parent.glob("*.rms-backup-*"))) == 1
    assert rms(tmp_path, "install", "--project", str(project), "--log") == 0  # replaced, not added twice
    assert len(read(path)["hooks"]["UserPromptSubmit"]) == 2
    assert read(path)["hooks"]["UserPromptSubmit"][1]["hooks"][0]["args"][-1].endswith("hook-log.jsonl")

    assert rms(tmp_path, "uninstall", "--project", str(project)) == 0
    assert read(path) == before
    assert len(list(path.parent.glob("*.rms-backup-*"))) == 3
    assert rms(tmp_path, "uninstall", "--project", str(project)) == 0
    assert len(list(path.parent.glob("*.rms-backup-*"))) == 3


def test_shared_group_keeps_the_other_hook(project):
    path = project / ".claude" / "settings.local.json"
    path.write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [OTHER, install.handler("i.db")]}]}}))
    assert install.uninstall(path)[0]
    assert read(path) == {"hooks": {"UserPromptSubmit": [{"hooks": [OTHER]}]}}


@pytest.mark.parametrize("text", ["{ // comment\n}", "[]", '{"hooks": []}', '{"hooks": {"UserPromptSubmit": {}}}'])
def test_unexpected_settings_are_left_alone(tmp_path, project, text):
    path = project / ".claude" / "settings.local.json"
    path.write_text(text)
    assert rms(tmp_path, "install", "--project", str(project)) == 2
    assert path.read_text() == text and list(path.parent.iterdir()) == [path]


def test_installed_command_runs(tmp_path, project):
    skill = tmp_path / "lib" / "pdf-tools"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: pdf-tools\ndescription: Merge PDF files\n---\n", encoding="utf-8")
    assert rms(tmp_path, "index", str(tmp_path / "lib")) == 0
    assert rms(tmp_path, "install", "--project", str(project)) == 0
    h = read(project / ".claude" / "settings.local.json")["hooks"]["UserPromptSubmit"][0]["hooks"][0]
    p = subprocess.run([h["command"], *h["args"]], input=b'{"prompt": "merge pdf"}', capture_output=True, cwd=project)
    assert p.returncode == 0 and b"pdf-tools" in p.stdout


def test_store_python_warns_but_installs(tmp_path, project, monkeypatch, capsys):
    exe = r"C:\Users\...\AppData\Local\Microsoft\WindowsApps\python.exe"
    monkeypatch.setattr(install, "hook_python", lambda: exe)
    assert rms(tmp_path, "install", "--project", str(project)) == 0
    err = capsys.readouterr().err
    assert "Microsoft Store Python" in err and "no index" in err
    assert read(project / ".claude" / "settings.local.json")["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"] == exe


def test_target_must_be_named(tmp_path):
    with pytest.raises(SystemExit):
        rms(tmp_path, "install")


def test_empty_index_warns(tmp_path, capsys):
    (tmp_path / "empty").mkdir()
    assert rms(tmp_path, "index", str(tmp_path / "empty")) == 0
    err = capsys.readouterr().err
    assert "WARNING: no skills were found" in err and str(tmp_path / "empty") in err
