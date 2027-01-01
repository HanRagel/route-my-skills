"""Command line: `rms index`, `rms route "..."`, `rms install` / `rms uninstall` for the Claude Code hook, and
`rms mcp` for the search_skills server."""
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


def cmd_mcp(args):
    from .mcp_server import main as serve  # imported here, so `rms index` does not pay for it

    return serve(args.index)


def _mcp_place(args):
    """(folder to run `claude mcp` in, scope, the folder in words)"""
    if args.user:
        return Path.home(), "user", "in any folder"
    folder = Path(args.project).resolve()
    return folder, "local", f"in {folder} (it applies to that folder, or to the whole git repository around it)"


def cmd_install(args):
    path = install.settings_path(args.project)
    log = Path(args.index).resolve().with_name("hook-log.jsonl") if args.log else None
    python = install.hook_python()
    folder, scope, where = _mcp_place(args)
    added = False
    try:
        install.check(path)  # before Claude Code's own settings are touched
        if args.search is not False:
            added = folder.is_dir() and install.add_server(folder, args.index, scope, python)
        # Without the server, the hook must not mention a tool that is not there, unless --search asks for it.
        changed, backup = install.install(path, args.index, log, python, added or args.search is True)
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
    if args.search is False:
        _remove_server(args, hint=True)
        return 0
    if added:
        print("\nsearch_skills tool added to Claude Code (MCP server `rms`), so Claude can also search the library itself. "
              "To install without it: rms install --no-search")
    else:
        print("\nThe search_skills tool was NOT added: the `claude` command was not found, or it did not accept the server "
              f"(another server may be called rms). To add it yourself, run this {where}:\n\n"
              f"  {install.mcp_add_command(args.index, python, scope)}\n")
        if not args.search:
            print("and then run `rms install` again with --search. The hook works without the tool.")
    repo = None if args.user else install.shared_repo(folder)
    if repo:
        print(f"note: Claude Code keeps one such tool for the whole git repository {repo}. Other projects in it use the same "
              "tool and index, and removing it here removes it for them too.")
    print('Claude Code asks before it first uses the tool. To allow it, add this to your settings:\n\n'
          '  "permissions": {"allow": ["mcp__rms__search_skills"]}')
    return 0


def _remove_server(args, hint):
    folder, scope, where = _mcp_place(args)
    removed = install.remove_server(folder, scope) if folder.is_dir() else False
    if removed:
        print("search_skills tool removed from Claude Code (MCP server `rms`)")
        repo = None if args.user else install.shared_repo(folder)
        if repo:
            print(f"note: it was shared by all projects in the git repository {repo}. If another one still uses the "
                  "router, run `rms install` there again.")
    elif removed is None and hint:
        print("could not ask Claude Code about the search_skills tool. If it was added, remove it with this command "
              f"{where}: claude mcp remove --scope {scope} rms")


def cmd_uninstall(args):
    path = install.settings_path(args.project)
    try:
        changed, backup = install.uninstall(path, args.index)
    except install.SettingsError as e:
        print(e, file=sys.stderr)
        return 2
    print(f"hook removed from {path}; backup: {backup}" if changed else f"no hook in {path}; nothing was changed")
    _remove_server(args, hint=changed)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="rms", description="Local skill router for Claude Code.")
    ap.add_argument("--index", default=str(default_index_path()), help="index file (default: %(default)s)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("index", help="index skill folders")
    pi.add_argument("skills", nargs="*", help="skill folders, first wins on a name clash "
                    "(default: managed, ~/.claude/skills, .claude/skills from here up to the git root, then skills synced "
                    "from claude.ai)")
    sub.add_parser("mcp", help="run the search_skills MCP server on stdin and stdout")
    pr = sub.add_parser("route", help="show the best skills for a request")
    pr.add_argument("query")
    pr.add_argument("-k", type=int, default=5)
    pr.add_argument("--json", action="store_true")
    for name, text in (("install", "add the hook and the search_skills tool to Claude Code"),
                       ("uninstall", "remove the hook and the tool")):
        p = sub.add_parser(name, help=text)
        where = p.add_mutually_exclusive_group(required=True)
        where.add_argument("--project", metavar="DIR", help="this project only (.claude/settings.local.json)")
        where.add_argument("--user", action="store_true", help="all projects (~/.claude/settings.json)")
        if name == "install":
            p.add_argument("--log", action="store_true", help="keep a local log of requests, suggestions and times "
                           "next to the index (off by default)")
            p.add_argument("--search", action=argparse.BooleanOptionalAction, default=None,
                           help="also give Claude the search_skills tool, through `claude mcp add`, and mention it in "
                           "messages that look Turkish (on by default; --no-search leaves it out and removes it)")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # piped output on Windows defaults to a legacy code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    return {"index": cmd_index, "route": cmd_route, "mcp": cmd_mcp,
            "install": cmd_install, "uninstall": cmd_uninstall}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
