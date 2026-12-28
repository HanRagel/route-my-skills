"""Command line: `rms index` builds the index, `rms route "..."` prints the best-matching skills."""
import argparse
import json
import sys
import time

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


def main(argv=None):
    ap = argparse.ArgumentParser(prog="rms", description="Local skill router for Claude Code.")
    ap.add_argument("--index", default=str(default_index_path()), help="index file (default: %(default)s)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("index", help="index skill folders")
    pi.add_argument("skills", nargs="*", help="skill folders, first wins on a name clash "
                    "(default: managed, ~/.claude/skills, then .claude/skills from here up to the git root)")
    pr = sub.add_parser("route", help="show the best skills for a request")
    pr.add_argument("query")
    pr.add_argument("-k", type=int, default=5)
    pr.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # piped output on Windows defaults to a legacy code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    return {"index": cmd_index, "route": cmd_route}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
