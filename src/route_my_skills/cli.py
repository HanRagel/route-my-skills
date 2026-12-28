"""Command line: `rms index`, `rms route "..."`, and `rms install` / `rms uninstall` for the Claude Code hook."""
import argparse
import json
import sys
import time
from pathlib import Path

from . import install
from .index import SkillIndex, default_index_path, default_roots


def cmd_index(args):
    roots = args.skills or default_roots()
    t = time.perf_counter()
    idx, rep = SkillIndex.build(roots)
    idx.save(args.index)
    idx.close()
    print(f"indexed {rep.indexed} skills from {len(roots)} folder(s) in {time.perf_counter() - t:.2f}s -> {args.index}")
    for path, reason in rep.skipped:
        print(f"skipped (frontmatter error): {path}: {reason}", file=sys.stderr)
    for name, kept, lost in rep.shadowed:
        print(f"shadowed: {name!r} at {lost} (Claude Code uses {kept})", file=sys.stderr)
    for path, msg in rep.warnings:
        print(f"warning: {path}: {msg}", file=sys.stderr)
    if rep.hidden:
        print(f"{len(rep.hidden)} skill(s) left out because of disable-model-invocation: true", file=sys.stderr)
    if not rep.indexed:
        print("WARNING: no skills were found, so the index is empty and nothing will be suggested. Searched "
              "<folder>/<skill>/SKILL.md in:", file=sys.stderr)
        for root in roots:
            print(f"  {root[0] if isinstance(root, tuple) else root}", file=sys.stderr)
        print("Give your library folder: rms index <folder>", file=sys.stderr)
    if rep.skipped:
        print(f"{len(rep.skipped)} skill(s) skipped because of frontmatter errors", file=sys.stderr)
    return 0


def cmd_route(args):
    try:
        idx = SkillIndex.load(args.index)
    except FileNotFoundError:
        print(f"no index at {args.index}; run `rms index` first", file=sys.stderr)
        return 2
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    hits = idx.route(args.query, args.k)
    idx.close()
    if args.json:
        print(json.dumps([{"name": e["name"], "score": round(s, 4), "path": e["path"]} for e, s in hits], ensure_ascii=False))
    else:
        for e, s in hits:
            print(f"{s:7.3f}  {e['name']}: {e['description'][:100]}")
    return 0


def cmd_install(args):
    path = install.settings_path(args.project)
    log = Path(args.index).resolve().with_name("hook-log.jsonl") if args.log else None
    python = install.hook_python()
    try:
        changed, backup = install.install(path, args.index, log, python)
    except install.SettingsError as e:
        print(e, file=sys.stderr)
        return 2
    print(f"hook added to {path}" if changed else f"hook already installed in {path}; nothing was changed")
    if backup:
        print(f"backup of the old settings: {backup}")
    if log:
        print(f"log: {log} (holds your messages in plain text; delete it when you like)")
    if install.is_store_python(python):
        print("warning: this is the Microsoft Store Python, which starts slowly. The hook works, but each message waits "
              "longer than with Python from python.org.", file=sys.stderr)
    if not Path(args.index).is_file():
        print(f"warning: no index at {args.index}; the hook stays silent until you run `rms index`", file=sys.stderr)
    return 0


def cmd_uninstall(args):
    path = install.settings_path(args.project)
    try:
        changed, backup = install.uninstall(path, args.index)
    except install.SettingsError as e:
        print(e, file=sys.stderr)
        return 2
    print(f"hook removed from {path}; backup: {backup}" if changed else f"no hook in {path}; nothing was changed")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="rms", description="Local skill router for Claude Code.")
    ap.add_argument("--index", default=str(default_index_path()), help="index file (default: %(default)s)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("index", help="index skill folders")
    pi.add_argument("skills", nargs="*", help="skill folders, first wins on a name clash "
                    "(default: managed, ~/.claude/skills, .claude/skills from here up to the git root, then skills synced "
                    "from claude.ai)")
    pr = sub.add_parser("route", help="show the best skills for a request")
    pr.add_argument("query")
    pr.add_argument("-k", type=int, default=5)
    pr.add_argument("--json", action="store_true")
    for name, text in (("install", "add the hook to Claude Code settings"), ("uninstall", "remove the hook")):
        p = sub.add_parser(name, help=text)
        where = p.add_mutually_exclusive_group(required=True)
        where.add_argument("--project", metavar="DIR", help="this project only (.claude/settings.local.json)")
        where.add_argument("--user", action="store_true", help="all projects (~/.claude/settings.json)")
        if name == "install":
            p.add_argument("--log", action="store_true", help="keep a local log of requests, suggestions and times "
                           "next to the index (off by default)")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # piped output on Windows defaults to a legacy code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    return {"index": cmd_index, "route": cmd_route, "install": cmd_install, "uninstall": cmd_uninstall}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
