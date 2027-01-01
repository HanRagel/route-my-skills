"""Add the hook to a Claude Code settings file, or take it out. Other settings are kept; the file is backed up first.

The search_skills server is added and removed through the `claude mcp` command, never by writing ~/.claude.json."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ENTRY = Path(__file__).resolve().with_name("_hook_entry.py")
SERVER = Path(__file__).resolve().with_name("_mcp_entry.py")
# One line without quotes, so that it is passed unchanged on every system. If the package was moved or deleted, or another
# branch is checked out, it exits with 0; `python <missing file>` would exit with 2, which blocks every message.
BOOT = ("import os,sys;p=sys.argv[1];os.path.isfile(p) or os._exit(0);"
        "sys.path.insert(0,os.path.dirname(os.path.dirname(p)));"
        "from route_my_skills._hook_entry import run;run(sys.argv[2:])")
EVENT = "UserPromptSubmit"
TIMEOUT = 10  # seconds


class SettingsError(ValueError):
    pass


def settings_path(project=None):
    """A project's local settings, because the entry holds paths of this computer; without a project, the user's."""
    if project is None:
        return Path.home() / ".claude" / "settings.json"
    return Path(project).resolve() / ".claude" / "settings.local.json"


def hook_python():
    """The interpreter behind a virtual environment: the hook needs only the standard library, and starts faster."""
    return getattr(sys, "_base_executable", None) or sys.executable


def is_store_python(exe):
    return "windowsapps" in str(exe).lower()


def handler(index, log=None, python=None, search=False):
    args = ["-I", "-S", "-c", BOOT, str(ENTRY), str(Path(index).resolve())]
    if search:
        args.append("--search")
    return {"type": "command", "command": str(python or hook_python()),
            "args": args + ([str(Path(log).resolve())] if log else []), "timeout": TIMEOUT}


def _is_ours(h):
    args = h.get("args") if isinstance(h, dict) else None
    return isinstance(args, list) and any(
        isinstance(a, str) and a.replace("\\", "/").endswith("route_my_skills/_hook_entry.py") for a in args)


def _read(path):
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise SettingsError(f"{path} is not valid JSON ({e}); nothing was changed") from None
    hooks = data.get("hooks", {}) if isinstance(data, dict) else None
    groups = hooks.get(EVENT, []) if isinstance(hooks, dict) else None
    if not isinstance(groups, list) or not all(isinstance(g, dict) and isinstance(g.get("hooks", []), list) for g in groups):
        raise SettingsError(f"{path} does not have the expected structure; nothing was changed")
    return data


def _without_ours(data):
    """A copy of the settings without our entries; groups and keys that this empties are dropped."""
    data = json.loads(json.dumps(data))
    groups = data.get("hooks", {}).get(EVENT, [])
    if not any(_is_ours(h) for g in groups for h in g.get("hooks", [])):
        return data
    kept = []
    for g in groups:
        rest = [h for h in g.get("hooks", []) if not _is_ours(h)]
        if rest or not g.get("hooks"):
            kept.append({**g, "hooks": rest} if "hooks" in g else g)
    data["hooks"][EVENT] = kept
    if not kept:
        del data["hooks"][EVENT]
    if not data["hooks"]:
        del data["hooks"]
    return data


def _write(path, data, backup_dir):
    """Back up, then replace the file in one step. Returns the backup path, or None if there was no file.

    Settings can hold keys, so the backup stays out of the project, where it could be committed, and both files keep
    the permissions of the old one."""
    path = path.resolve()  # keep a symlinked settings file a symlink
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    exists = path.is_file()
    if exists:
        backup_dir = Path(backup_dir)
        backup_dir.mkdir(parents=True, exist_ok=True)
        name = f"{path.parent.parent.name}-{path.name}"
        stamp, n = time.strftime("%Y%m%d-%H%M%S"), 0
        while backup is None or backup.exists():
            backup = backup_dir / (f"{name}.rms-backup-{stamp}" + (f"-{n}" if n else ""))
            n += 1
        shutil.copy2(path, backup)
    tmp = path.with_name(path.name + ".rms-tmp")
    tmp.unlink(missing_ok=True)
    tmp.touch(0o600 if exists else 0o666)
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if exists:
        shutil.copymode(path, tmp)
    os.replace(tmp, path)
    return backup


def _backup_dir(index):
    return Path(index).resolve().parent / "settings-backups"


def check(path):
    """Raises SettingsError if `install` would refuse this file."""
    _read(Path(path))


def install(path, index, log=None, python=None, search=False):
    """Returns (changed, backup path or None). Installing again replaces our entry. Backups go next to the index."""
    path, old = Path(path), _read(Path(path))
    new = _without_ours(old)
    new.setdefault("hooks", {}).setdefault(EVENT, []).append({"hooks": [handler(index, log, python, search)]})
    if new == old:
        return False, None
    return True, _write(path, new, _backup_dir(index))


def uninstall(path, index):
    path, old = Path(path), _read(Path(path))
    new = _without_ours(old)
    if new == old:
        return False, None
    return True, _write(path, new, _backup_dir(index))


def mcp_add_command(index, python=None, scope="local"):
    """The `claude mcp add` command for the search_skills server, from code.claude.com/docs/en/mcp (read 2026-12-28).

    Local scope adds the server to the folder the command is run in, or to the git repository around it; user scope adds it to all projects.
    Everything after `--` is the command Claude Code runs, untouched. This is the line to run by hand when
    `add_server` could not."""
    return (f'claude mcp add --transport stdio --scope {scope} rms -- "{python or hook_python()}" -I '
            f'"{SERVER}" "{Path(index).resolve()}"')


def shared_repo(folder):
    """The git repository around `folder`, or None if the folder is its root or in none. Claude Code keeps local servers
    per repository, so all projects inside one share the server (seen with 2.1.358)."""
    folder = Path(folder).resolve()
    root = next((p for p in (folder, *folder.parents) if (p / ".git").exists()), folder)
    return None if root == folder else root


def find_claude():
    return shutil.which("claude")


def _claude_mcp(folder, *args):
    """(exit code, output) of `claude mcp ...` run in `folder`, or None if it could not be run."""
    exe = find_claude()
    if not exe:
        return None
    if exe.lower().endswith((".cmd", ".bat")) and any(c in a for a in args for c in '&|<>^%!"'):
        return None  # cmd.exe would read these as its own syntax
    try:
        p = subprocess.run([exe, "mcp", *args], cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return p.returncode, p.stdout


def _our_server(folder, scope):
    """What `claude mcp get rms` says if that is our server in this scope; "" if it is not; None if Claude Code did
    not run. The scope matters: a server of the same name in another scope must be left alone."""
    r = _claude_mcp(folder, "get", "rms")
    if r is None:
        return None
    code, out = r
    ours = (code == 0 and f"scope: {scope} " in out.lower()
            and "route_my_skills/_mcp_entry.py" in out.replace("\\", "/"))
    return out if ours else ""


def add_server(folder, index, scope="local", python=None):
    """Add the search_skills server to Claude Code; an older entry of ours is replaced. True if it is there now."""
    command = [str(python or hook_python()), "-I", str(SERVER), str(Path(index).resolve())]
    add = ("add", "--transport", "stdio", "--scope", scope, "rms", "--", *command)
    r = _claude_mcp(folder, *add)
    if r is None or r[0] == 0:
        return r is not None
    old = _our_server(folder, scope)
    if not old:
        return False  # another error, or someone else's server called rms
    if f"Command: {command[0]}\n" in old and f"Args: {' '.join(command[1:])}\n" in old:
        return True
    if not remove_server(folder, scope):
        return False
    r = _claude_mcp(folder, *add)
    return r is not None and r[0] == 0


def remove_server(folder, scope="local"):
    """True if our server was removed, False if there was none, None if that could not be checked or done."""
    old = _our_server(folder, scope)
    if not old:
        return None if old is None else False
    r = _claude_mcp(folder, "remove", "--scope", scope, "rms")
    return True if r is not None and r[0] == 0 else None
