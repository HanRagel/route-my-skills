"""Build, save and load the skill index.

A skill is a directory with a SKILL.md file. Skill roots are scanned one level deep (`<root>/<name>/SKILL.md`),
as Claude Code does. Skills whose frontmatter cannot be parsed are not indexed; they are returned in
`IndexReport.skipped` with the reason, so the caller can show them.

Same-name skills follow Claude Code's documented precedence (code.claude.com/docs/en/skills, "Resolve skills
that share a name", read 2026-12-28): enterprise over personal, personal over project. Among other folders
(like `--add-dir`), the folder given first wins. The losing skills are reported in `IndexReport.shadowed`.
Skills downloaded from claude.ai lose to local ones. Nested project skills, plugin skills (`plugin:skill`) and
prefixed added-directory names are not modelled yet.

The index is one SQLite file (standard library). Term scores are computed when the index is built, so routing reads
only the rows of the words in the request and adds them up; nothing else is loaded.
"""
from __future__ import annotations

import os
import sqlite3
import sys
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

from .bm25f import BM25F
from .search import INDEX_VERSION, blob, open_index, search
from .skillmd import SkillParseError, load_skill
from .text import tokens

SCHEMA = """
CREATE TABLE skills (id INTEGER PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL, path TEXT NOT NULL);
CREATE TABLE terms (term TEXT PRIMARY KEY, docs BLOB NOT NULL, scores BLOB NOT NULL) WITHOUT ROWID;
"""


LEVEL_RANK = {"enterprise": 0, "personal": 1, "project": 2, "other": 3, "synced": 4}


def managed_skills_dir():
    """Managed (enterprise) skills folder. The Windows path is the one Claude Code 2.1.358 logs; the macOS and
    Linux paths follow the documented managed-settings folders."""
    if sys.platform == "win32":
        return Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "ClaudeCode" / ".claude" / "skills"
    if sys.platform == "darwin":
        return Path("/Library/Application Support/ClaudeCode/.claude/skills")
    return Path("/etc/claude-code/.claude/skills")


def default_roots(cwd=None):
    """[(folder, level)]: managed, personal, project folders from cwd up to the git root, then claude.ai skills.

    Claude Code downloads the skills of the signed-in claude.ai account to `~/.claude/skills/synced/<account>/<name>`
    and loads them; a local skill with the same name wins (code.claude.com/docs/en/skills, "Skills synced from
    claude.ai", read 2026-12-28). The files do not say which account is signed in, so all of them are scanned."""
    cwd = Path(cwd or Path.cwd()).resolve()
    roots = [(managed_skills_dir(), "enterprise"), (Path.home() / ".claude" / "skills", "personal")]
    for d in [cwd, *cwd.parents]:
        roots.append((d / ".claude" / "skills", "project"))
        if (d / ".git").exists():
            break
    synced = Path.home() / ".claude" / "skills" / "synced"
    if synced.is_dir():
        roots += [(d, "synced") for d in sorted(synced.iterdir()) if d.is_dir() and not d.name.startswith(".")]
    return roots


def default_index_path():
    base = os.environ.get("RMS_HOME")
    return Path(base) / "index.db" if base else Path.home() / ".route-my-skills" / "index.db"


@dataclass
class IndexReport:
    indexed: int = 0
    skipped: list = field(default_factory=list)  # (path, reason)
    hidden: list = field(default_factory=list)  # paths of skills with disable-model-invocation: true
    shadowed: list = field(default_factory=list)  # (name, winning path, shadowed path)
    warnings: list = field(default_factory=list)  # (path, message)


def skill_fields(skill):
    return {"name": tokens(skill.name.replace("-", " ")), "description": tokens(skill.description),
            "when_to_use": tokens(skill.when_to_use), "body": tokens(skill.body)}


class SkillIndex:
    """An open index. Build it with `build` or `from_skills`, or open a saved one with `load`; then `close` it."""

    def __init__(self, db):
        self.db = db
        self.size = db.execute("SELECT count(*) FROM skills").fetchone()[0]

    def close(self):
        self.db.close()

    @property
    def entries(self):
        rows = self.db.execute("SELECT name, description, path FROM skills ORDER BY id")
        return [{"name": n, "description": d, "path": p} for n, d, p in rows]

    @classmethod
    def from_skills(cls, skills):
        db, model = sqlite3.connect(":memory:"), BM25F()
        db.executescript(SCHEMA)
        for skill in skills:
            row = (model.add(skill_fields(skill)), skill.name, skill.description, str(skill.path))
            db.execute("INSERT INTO skills VALUES (?, ?, ?, ?)", row)
        db.executemany("INSERT INTO terms VALUES (?, ?, ?)",
                       ((t, blob("I", docs), blob("f", scores)) for t, docs, scores in model.impacts()))
        db.execute(f"PRAGMA user_version = {INDEX_VERSION}")
        db.commit()
        return cls(db)

    @classmethod
    def build(cls, roots):
        """roots: folders or (folder, level) pairs; level is a key of LEVEL_RANK."""
        report, best = IndexReport(), {}
        pairs = [(Path(r), "other") if not isinstance(r, tuple) else (Path(r[0]), r[1]) for r in roots]
        for order, (root, level) in enumerate(pairs):
            root = Path(os.path.abspath(root))  # the hook runs in other folders, so the index needs full paths
            if not root.is_dir():
                continue
            for md in sorted(root.glob("*/SKILL.md")):
                try:
                    skill = load_skill(md)
                except SkillParseError as e:
                    report.skipped.append((str(md), e.reason if not e.line else f"line {e.line}: {e.reason}"))
                    continue
                rank = (LEVEL_RANK[level], order)
                old = best.get(skill.name)
                if old is None or rank < old[0]:
                    if old is not None:
                        report.shadowed.append((skill.name, str(md), str(old[1].path)))
                    best[skill.name] = (rank, skill)
                else:
                    report.shadowed.append((skill.name, str(old[1].path), str(md)))
        skills = [skill for _, skill in sorted(best.values(), key=lambda v: (v[0], v[1].name))]
        # The author reserved these for `/name`, so they must not be suggested to the model.
        report.hidden = [str(s.path) for s in skills if str(s.meta.get("disable-model-invocation")).lower() == "true"]
        skills = [s for s in skills if str(s.path) not in report.hidden]
        for skill in skills:
            report.warnings += [(str(skill.path), w) for w in skill.warnings]
        report.indexed = len(skills)
        return cls.from_skills(skills), report

    def route(self, query, k=5):
        """Top-k skills for a request: [(entry, score)]. Repeated words in the request count once."""
        return [({"name": n, "description": d, "path": p}, s) for n, d, p, s in search(self.db, query, k)]

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.unlink(missing_ok=True)
        with closing(sqlite3.connect(tmp)) as out:
            self.db.backup(out)
        tmp.replace(path)

    @classmethod
    def load(cls, path):
        path = Path(path)
        if not path.is_file():
            raise FileNotFoundError(path)
        return cls(open_index(path))
