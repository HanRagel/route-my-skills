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


@pytest.fixture(autouse=True)
def no_claude(monkeypatch):
    """The tests never touch the Claude Code of this computer."""
    monkeypatch.setattr(install, "find_claude", lambda: None)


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


def entry(project):
    (group,) = read(project / ".claude" / "settings.local.json")["hooks"]["UserPromptSubmit"]
    return group["hooks"][0]["args"]


class FakeClaude:
    """`claude mcp add/get/remove`, with the exit codes and the output of Claude Code 2.1.358."""

    def __init__(self):
        self.servers, self.calls = {}, []

    def __call__(self, folder, *args):
        self.calls.append((folder, args))
        if args[0] == "add":
            scope, command = args[4], args[7:]
            if scope in self.servers:
                return 1, f"MCP server rms already exists in {scope} config\n"
            self.servers[scope] = command
            return 0, "Added\n"
        if args[0] == "remove":
            return (0, "Removed\n") if self.servers.pop(args[2], None) else (1, "No MCP server\n")
        for scope in ("local", "user"):
            if scope in self.servers:
                exe, *rest = self.servers[scope]
                return 0, (f"rms:\n  Scope: {scope.title()} config (private)\n  Type: stdio\n"
                           f"  Command: {exe}\n  Args: {' '.join(rest)}\n\nTo remove this server, run: ...\n")
        return 1, 'No MCP server named "rms".\n'


@pytest.fixture
def claude(monkeypatch):
    fake = FakeClaude()
    monkeypatch.setattr(install, "_claude_mcp", fake)
    return fake


def test_install_adds_the_search_tool_and_uninstall_removes_it(tmp_path, project, claude, capsys):
    assert rms(tmp_path, "install", "--project", str(project)) == 0
    assert entry(project)[-1] == "--search"
    command = (install.hook_python(), "-I", str(install.SERVER), str(tmp_path / "index.db"))
    assert claude.servers == {"local": command} and claude.calls[0][0] == project.resolve()
    out = capsys.readouterr().out
    assert "tool added" in out and "--no-search" in out and "mcp__rms__search_skills" in out and "mcp add" not in out

    after = read(project / ".claude" / "settings.local.json")
    assert rms(tmp_path, "install", "--project", str(project), "--search") == 0  # the old option: the same result
    assert read(project / ".claude" / "settings.local.json") == after and claude.servers == {"local": command}
    assert not any(args[0] == "remove" for _, args in claude.calls)

    assert rms(tmp_path, "uninstall", "--project", str(project)) == 0
    assert claude.servers == {} and "hooks" not in read(project / ".claude" / "settings.local.json")


def test_no_search_leaves_the_tool_out_and_removes_it(tmp_path, project, claude):
    assert rms(tmp_path, "install", "--project", str(project), "--no-search") == 0
    assert claude.servers == {} and not any(args[0] == "add" for _, args in claude.calls)
    assert entry(project) == install.handler(tmp_path / "index.db")["args"] and "--search" not in entry(project)
    assert rms(tmp_path, "install", "--project", str(project)) == 0  # an older install without the tool gets it
    assert entry(project)[-1] == "--search" and "local" in claude.servers
    assert rms(tmp_path, "install", "--project", str(project), "--no-search") == 0
    assert "--search" not in entry(project) and claude.servers == {}


def test_server_entry_with_old_paths_is_replaced(tmp_path, project, claude):
    claude.servers["local"] = ("old-python", "-I", r"C:\old\route_my_skills\_mcp_entry.py", "old.db")
    assert rms(tmp_path, "install", "--project", str(project)) == 0
    assert claude.servers["local"][-1] == str(tmp_path / "index.db")


def test_another_server_with_our_name_is_left_alone(tmp_path, project, claude, capsys):
    claude.servers["local"] = theirs = ("node", "rms.js")
    assert rms(tmp_path, "install", "--project", str(project)) == 0
    assert "--search" not in entry(project) and "NOT added" in capsys.readouterr().out
    assert rms(tmp_path, "uninstall", "--project", str(project)) == 0
    assert claude.servers == {"local": theirs}


def test_uninstall_from_a_project_keeps_the_server_of_the_user(tmp_path, project, claude, monkeypatch):
    monkeypatch.setattr(install.Path, "home", lambda: tmp_path)
    assert rms(tmp_path, "install", "--user") == 0
    assert list(claude.servers) == ["user"] and claude.calls[0][0] == tmp_path
    assert rms(tmp_path, "uninstall", "--project", str(project)) == 0
    assert list(claude.servers) == ["user"]
    assert rms(tmp_path, "uninstall", "--user") == 0
    assert claude.servers == {}


def test_broken_settings_stop_before_the_server_is_added(tmp_path, project, claude):
    (project / ".claude" / "settings.local.json").write_text("{ // comment\n}")
    assert rms(tmp_path, "install", "--project", str(project)) == 2
    assert claude.calls == []


def test_without_claude_the_hook_is_installed_and_the_command_is_printed(tmp_path, project, capsys):
    assert rms(tmp_path, "install", "--project", str(project)) == 0
    assert "--search" not in entry(project)  # the hook must not mention a tool that is not there
    out = capsys.readouterr().out
    assert "NOT added" in out and "again with --search" in out
    assert "claude mcp add --transport stdio --scope local rms -- " in out
    assert f'"{install.SERVER}" "{tmp_path / "index.db"}"' in out
    assert f"in {project.resolve()} " in out  # local scope depends on the folder the command is run in

    assert rms(tmp_path, "install", "--project", str(project), "--search") == 0  # as before: the flag is written anyway
    assert entry(project)[-1] == "--search" and "claude mcp add" in capsys.readouterr().out
    assert rms(tmp_path, "uninstall", "--project", str(project)) == 0
    assert "claude mcp remove --scope local rms" in capsys.readouterr().out


def test_characters_that_cmd_exe_reads_are_not_passed_to_a_batch_file(tmp_path, monkeypatch):
    monkeypatch.setattr(install, "find_claude", lambda: r"C:\npm\claude.CMD")
    monkeypatch.setattr(install.subprocess, "run", lambda *a, **k: pytest.fail("must not run"))
    assert install.add_server(tmp_path, tmp_path / "a&b" / "index.db") is False


def test_projects_in_one_repository_are_told_that_they_share_the_server(tmp_path, project, claude, capsys):
    assert rms(tmp_path, "install", "--project", str(project)) == 0
    assert "whole git repository" not in capsys.readouterr().out
    (tmp_path / ".git").mkdir()
    assert rms(tmp_path, "install", "--project", str(project)) == 0
    assert f"whole git repository {tmp_path.resolve()}" in capsys.readouterr().out
    assert rms(tmp_path, "uninstall", "--project", str(project)) == 0
    assert "run `rms install` there again" in capsys.readouterr().out
    (project / ".git").mkdir()  # its own repository: nothing is shared
    assert install.shared_repo(project) is None
