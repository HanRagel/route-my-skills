"""Add the hook to a Claude Code settings file, or take it out. Other settings are kept; the file is backed up first."""
import json
import os
import shutil
import sys
import time
from pathlib import Path

ENTRY = Path(__file__).resolve().with_name("_hook_entry.py")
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


def handler(index, log=None, python=None):
    args = ["-I", "-S", str(ENTRY), str(Path(index).resolve())]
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


def _write(path, data):
    """Back up, then replace the file in one step. Returns the backup path, or None if there was no file."""
    path = path.resolve()  # keep a symlinked settings file a symlink
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    if path.is_file():
        stamp, n = time.strftime("%Y%m%d-%H%M%S"), 0
        while backup is None or backup.exists():
            backup = path.with_name(f"{path.name}.rms-backup-{stamp}" + (f"-{n}" if n else ""))
            n += 1
        shutil.copy2(path, backup)
    tmp = path.with_name(path.name + ".rms-tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return backup


def install(path, index, log=None, python=None):
    """Returns (changed, backup path or None). Installing again replaces our entry."""
    path, old = Path(path), _read(Path(path))
    new = _without_ours(old)
    new.setdefault("hooks", {}).setdefault(EVENT, []).append({"hooks": [handler(index, log, python)]})
    if new == old:
        return False, None
    return True, _write(path, new)


def uninstall(path):
    path, old = Path(path), _read(Path(path))
    new = _without_ours(old)
    if new == old:
        return False, None
    return True, _write(path, new)
