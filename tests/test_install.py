import json
import os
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
    assert ours["args"][:4] == ["-I", "-S", "-c", install.BOOT] and len(ours["args"]) == 6 and "matcher" not in groups[1]
    backups = list((tmp_path / "settings-backups").glob("p-settings.local.json.rms-backup-*"))
    assert len(backups) == 1 and backups[0].read_bytes() == original

    assert rms(tmp_path, "install", "--project", str(project)) == 0  # again: no change, no new backup
    assert read(path) == after and len(list((tmp_path / "settings-backups").glob("p-settings.local.json.rms-backup-*"))) == 1
    assert rms(tmp_path, "install", "--project", str(project), "--log") == 0  # replaced, not added twice
    assert len(read(path)["hooks"]["UserPromptSubmit"]) == 2
    assert read(path)["hooks"]["UserPromptSubmit"][1]["hooks"][0]["args"][-1].endswith("hook-log.jsonl")

    assert rms(tmp_path, "uninstall", "--project", str(project)) == 0
    assert read(path) == before
    assert len(list((tmp_path / "settings-backups").glob("p-settings.local.json.rms-backup-*"))) == 3
    assert rms(tmp_path, "uninstall", "--project", str(project)) == 0
    assert len(list((tmp_path / "settings-backups").glob("p-settings.local.json.rms-backup-*"))) == 3


def test_nothing_is_left_in_the_project(tmp_path, project):
    path = project / ".claude" / "settings.local.json"
    path.write_text("{}")
    assert rms(tmp_path, "install", "--project", str(project)) == 0
    assert list(path.parent.iterdir()) == [path]


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions")
def test_permissions_are_kept(tmp_path, project):
    path = project / ".claude" / "settings.local.json"
    path.write_text('{"env": {"KEY": "x"}}')
    path.chmod(0o600)
    assert rms(tmp_path, "install", "--project", str(project)) == 0
    backup, = (tmp_path / "settings-backups").iterdir()
    assert [f.stat().st_mode & 0o777 for f in (path, backup)] == [0o600, 0o600]


def test_entry_of_the_first_version_is_replaced(tmp_path, project):
    path = project / ".claude" / "settings.local.json"
    old = {"type": "command", "command": "python", "args": ["-I", "-S", str(install.ENTRY), "i.db"], "timeout": 10}
    path.write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [old]}]}}))
    assert rms(tmp_path, "install", "--project", str(project)) == 0
    (group,) = read(path)["hooks"]["UserPromptSubmit"]
    assert [h["args"][2:4] for h in group["hooks"]] == [["-c", install.BOOT]]


def test_shared_group_keeps_the_other_hook(tmp_path, project):
    path = project / ".claude" / "settings.local.json"
    path.write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [OTHER, install.handler("i.db")]}]}}))
    assert install.uninstall(path, tmp_path / "index.db")[0]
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


def test_search_option_writes_the_flag_and_prints_the_commands(tmp_path, project, capsys):
    assert rms(tmp_path, "install", "--project", str(project), "--search") == 0
    h = read(project / ".claude" / "settings.local.json")["hooks"]["UserPromptSubmit"][0]["hooks"][0]
    assert h["args"][-1] == "--search" and str(install.ENTRY) in h["args"]
    out = capsys.readouterr().out
    assert "claude mcp add --transport stdio --scope local rms -- " in out
    assert f'"{install.SERVER}" "{tmp_path / "index.db"}"' in out
    assert "mcp__rms__search_skills" in out and "claude mcp remove --scope local rms" in out
    assert f"in {project.resolve()} " in out  # local scope depends on the folder the command is run in


def test_search_option_for_the_user_adds_the_server_for_all_projects(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(install.Path, "home", lambda: tmp_path)
    assert rms(tmp_path, "install", "--user", "--search") == 0
    out = capsys.readouterr().out
    assert "--scope user rms -- " in out and "claude mcp remove --scope user rms" in out and "--scope local" not in out


def test_without_the_search_option_the_entry_is_unchanged(tmp_path, project, capsys):
    assert rms(tmp_path, "install", "--project", str(project)) == 0
    h = read(project / ".claude" / "settings.local.json")["hooks"]["UserPromptSubmit"][0]["hooks"][0]
    assert h == install.handler(tmp_path / "index.db") and "--search" not in h["args"]
    assert "claude mcp add" not in capsys.readouterr().out


def test_search_entry_is_replaced_and_removed(tmp_path, project):
    settings = project / ".claude" / "settings.local.json"
    assert rms(tmp_path, "install", "--project", str(project), "--search") == 0
    assert rms(tmp_path, "install", "--project", str(project)) == 0  # installing again drops the option
    groups = read(settings)["hooks"]["UserPromptSubmit"]
    assert len(groups) == 1 and "--search" not in groups[0]["hooks"][0]["args"]
    assert rms(tmp_path, "install", "--project", str(project), "--search") == 0
    assert rms(tmp_path, "uninstall", "--project", str(project)) == 0
    assert "hooks" not in read(settings)
