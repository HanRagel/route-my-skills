"""Select a phase 0 test catalog from the SkillRet train pool.

Usage: python -I select_catalog.py <skillret_dir> <out_json> [size]
Skills are made safe to run: any skill whose frontmatter declares hooks or allowed-tools, or whose
body uses dynamic `!` command injection, is dropped, and the kept frontmatter is reduced to
name + description.
"""
import json, random, re, sys

SEED = 20261227
UNSAFE = re.compile(r"^\s*(hooks|allowed-tools|context|agent|model|shell)\s*:", re.M)
NAME_OK = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")


def split_frontmatter(md):
    if md.startswith("---"):
        end = md.find("\n---", 3)
        if end != -1:
            return md[3:end], md[end + 4:]
    return "", md


def main():
    src, out = sys.argv[1], sys.argv[2]
    size = int(sys.argv[3]) if len(sys.argv) > 3 else 400
    rows = [json.loads(l) for l in open(f"{src}/data/skills/train.jsonl", encoding="utf-8")]
    seen, kept = set(), []
    for r in rows:
        fm, body = split_frontmatter(r["skill_md"])
        name = r["name"].strip().lower()
        if not NAME_OK.match(name) or name in seen:
            continue
        if UNSAFE.search(fm) or "!`" in body or not r["description"].strip():
            continue
        seen.add(name)
        kept.append({"id": r["id"], "name": name, "description": " ".join(r["description"].split()),
                     "body": body.strip(), "license": r["license"], "source_url": r["source_url"]})
    random.Random(SEED).shuffle(kept)
    json.dump({"seed": SEED, "eligible": len(kept), "skills": kept[:size]}, open(out, "w", encoding="utf-8"))
    print(f"eligible {len(kept)} of {len(rows)}; wrote {min(size, len(kept))}")


if __name__ == "__main__":
    main()
