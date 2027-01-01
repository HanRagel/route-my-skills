"""Build the wheel, install it in an empty virtual environment and use it the way the README says.

The pytest run uses an editable install, so a file missing from the wheel would go unnoticed there.
Standard library only; pip needs the network once, for the build backend. Nothing is published.
Usage: python tools/check_package.py
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import venv
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILLS = {
    "pdf-tools": "Extract text and tables from PDF files",
    "sql-review": "Review SQL queries for slow joins and missing indexes",
    "logo-design": "Draw simple logos and icons as SVG",
}
MESSAGE = "pull the tables out of this pdf"


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        check(Path(tmp).resolve())


def check(tmp):
    home, work = tmp / "home", tmp / "my işler"  # a space and a non-ASCII letter, as in real folders
    home.mkdir()
    work.mkdir()
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "RMS_HOME", "VIRTUAL_ENV")}
    env.update(HOME=str(home), USERPROFILE=str(home), PYTHONUTF8="1")

    def run(*cmd, stdin=None, env=env):
        r = subprocess.run([str(c) for c in cmd], cwd=work, env=env, input=stdin, capture_output=True,
                           encoding="utf-8", timeout=300)
        assert r.returncode == 0, f"exit {r.returncode}: {cmd}\n{r.stdout}\n{r.stderr}"
        return r.stdout

    # Build from a copy, so that an old build/ folder cannot put stale files in the wheel.
    source = tmp / "source"
    shutil.copytree(REPO / "src", source / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    for name in ("pyproject.toml", "README.md", "LICENSE"):
        shutil.copy(REPO / name, source)
    run(sys.executable, "-m", "pip", "wheel", "--no-deps", "-w", tmp / "dist", source)
    (wheel,) = (tmp / "dist").glob("*.whl")
    names = zipfile.ZipFile(wheel).namelist()
    modules = {f"route_my_skills/{p.name}" for p in (REPO / "src" / "route_my_skills").glob("*.py")}
    assert modules == {n for n in names if ".dist-info/" not in n}, f"unexpected wheel content: {names}"
    assert any(n.endswith("LICENSE") for n in names), "the wheel has no LICENSE"
    print(f"ok: {wheel.name} holds {len(modules)} modules and the license")

    venv.create(tmp / "venv", with_pip=True)
    bin_dir = tmp / "venv" / ("Scripts" if os.name == "nt" else "bin")
    python, rms = bin_dir / "python", bin_dir / "rms"
    run(python, "-m", "pip", "install", "--no-index", wheel)  # no index: the package must need nothing else
    assert "install" in run(rms, "--help")
    print("ok: installs without any other package, and rms starts")

    for name, description in SKILLS.items():
        (work / "library" / name).mkdir(parents=True)
        (work / "library" / name / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: {description}\n---\nbody\n", encoding="utf-8")
    assert "indexed 3 skills" in run(rms, "index", "library")
    assert json.loads(run(rms, "route", MESSAGE, "--json"))[0]["name"] == "pdf-tools"
    print("ok: rms index and rms route")

    (work / "project").mkdir()
    settings = work / "project" / ".claude" / "settings.local.json"
    # Without `claude` on the PATH, so that the check gives the same result on every computer. Then the hook is installed,
    # and the command that adds the search_skills server is printed instead of run.
    no_claude = {**env, "PATH": str(bin_dir)}
    printed = run(rms, "install", "--project", "project", env=no_claude)
    (group,) = json.loads(settings.read_text(encoding="utf-8"))["hooks"]["UserPromptSubmit"]
    (hook,) = group["hooks"]
    event = json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": MESSAGE, "cwd": str(work)})
    assert "pdf-tools" in run(hook["command"], *hook["args"], stdin=event)
    print("ok: rms install, and the hook entry it wrote suggests the right skill")

    (line,) = [x for x in printed.splitlines() if x.strip().startswith("claude mcp add")]
    requests = [
        {"id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "check", "version": "0"}}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/call", "params": {"name": "search_skills", "arguments": {"query": MESSAGE}}},
    ]
    stdin = "".join(json.dumps({"jsonrpc": "2.0", **r}) + "\n" for r in requests)
    answers = [json.loads(x) for x in run(*shlex.split(line.split(" -- ", 1)[1]), stdin=stdin).splitlines()]
    (answer,) = [a for a in answers if a.get("id") == 2]
    assert "pdf-tools" in json.dumps(answer["result"]) and not answer["result"].get("isError"), answer
    print("ok: the printed MCP server command answers search_skills")

    run(rms, "uninstall", "--project", "project", env=no_claude)
    assert "hooks" not in json.loads(settings.read_text(encoding="utf-8"))
    run(rms, "install", "--project", "project", "--no-search", env=no_claude)
    run(python, "-m", "pip", "uninstall", "-y", "route-my-skills")
    assert run(hook["command"], *hook["args"], stdin=event) == ""
    print("ok: rms uninstall removes the entry, and a hook left behind without the package stays silent")


if __name__ == "__main__":
    main()
