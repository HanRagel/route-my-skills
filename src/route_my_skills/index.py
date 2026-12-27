"""Build, save and load the skill index.

A skill is a directory with a SKILL.md file. Skill roots are scanned one level deep (`<root>/<name>/SKILL.md`),
as Claude Code does. Skills whose frontmatter cannot be parsed are not indexed; they are returned in
`IndexReport.skipped` with the reason, so the caller can show them.

Same-name skills follow Claude Code's documented precedence (code.claude.com/docs/en/skills, "Resolve skills
that share a name", read 2026-12-28): enterprise over personal, personal over project. Among other folders
(like `--add-dir`), the folder given first wins. The losing skills are reported in `IndexReport.shadowed`.
Nested project skills, plugin skills (`plugin:skill`) and prefixed added-directory names are not modelled yet.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .bm25f import BM25F
from .skillmd import SkillParseError, load_skill
from .text import tokens

INDEX_VERSION = 1


LEVEL_RANK = {"enterprise": 0, "personal": 1, "project": 2, "other": 3}


def managed_skills_dir():
    """Managed (enterprise) skills folder. The Windows path is the one Claude Code 2.1.358 logs; the macOS and
    Linux paths follow the documented managed-settings folders."""
    if sys.platform == "win32":
        return Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "ClaudeCode" / ".claude" / "skills"
    if sys.platform == "darwin":
        return Path("/Library/Application Support/ClaudeCode/.claude/skills")
    return Path("/etc/claude-code/.claude/skills")


def default_roots(cwd=None):
    """[(folder, level)]: managed, personal, then project folders from cwd up to the git root."""
    cwd = Path(cwd or Path.cwd()).resolve()
    roots = [(managed_skills_dir(), "enterprise"), (Path.home() / ".claude" / "skills", "personal")]
    for d in [cwd, *cwd.parents]:
        roots.append((d / ".claude" / "skills", "project"))
        if (d / ".git").exists():
            break
    return roots


def default_index_path():
    base = os.environ.get("RMS_HOME")
    return Path(base) / "index.json" if base else Path.home() / ".route-my-skills" / "index.json"


@dataclass
class IndexReport:
    indexed: int = 0
    skipped: list = field(default_factory=list)  # (path, reason)
    shadowed: list = field(default_factory=list)  # (name, winning path, shadowed path)
    warnings: list = field(default_factory=list)  # (path, message)


def skill_fields(skill):
    return {"name": tokens(skill.name.replace("-", " ")), "description": tokens(skill.description),
            "when_to_use": tokens(skill.when_to_use)}


class SkillIndex:
    def __init__(self, entries=None, model=None):
        self.entries = entries or []  # [{"name", "description", "path"}]
        self.model = model or BM25F()

    @classmethod
    def build(cls, roots):
        """roots: folders or (folder, level) pairs; level is enterprise, personal, project or other."""
        idx, report, best = cls(), IndexReport(), {}
        pairs = [(Path(r), "other") if not isinstance(r, tuple) else (Path(r[0]), r[1]) for r in roots]
        for order, (root, level) in enumerate(pairs):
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
        for _, skill in sorted(best.values(), key=lambda v: (v[0], v[1].name)):
            report.warnings += [(str(skill.path), w) for w in skill.warnings]
            idx.model.add(skill_fields(skill))
            idx.entries.append({"name": skill.name, "description": skill.description, "path": str(skill.path)})
            report.indexed += 1
        return idx, report

    def route(self, query, k=5):
        """Top-k skills for a request: [(entry, score)]."""
        return [(self.entries[d], s) for d, s in self.model.top(tokens(query), k)]

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"version": INDEX_VERSION, "entries": self.entries, "bm25f": self.model.to_dict()}
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("version") != INDEX_VERSION:
            raise ValueError(f"index version {data.get('version')} is not {INDEX_VERSION}; run `rms index` again")
        return cls(data["entries"], BM25F.from_dict(data["bm25f"]))
