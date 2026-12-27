"""Build, save and load the skill index.

A skill is a directory with a SKILL.md file. Skill roots are scanned one level deep (`<root>/<name>/SKILL.md`),
as Claude Code does. Skills whose frontmatter cannot be parsed are not indexed; they are returned in
`IndexReport.skipped` with the reason, so the caller can show them.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from .bm25f import BM25F
from .skillmd import SkillParseError, load_skill
from .text import tokens

INDEX_VERSION = 1


def default_roots(cwd=None):
    cwd = Path(cwd or Path.cwd())
    return [Path.home() / ".claude" / "skills", cwd / ".claude" / "skills"]


def default_index_path():
    base = os.environ.get("RMS_HOME")
    return Path(base) / "index.json" if base else Path.home() / ".route-my-skills" / "index.json"


@dataclass
class IndexReport:
    indexed: int = 0
    skipped: list = field(default_factory=list)  # (path, reason)
    duplicates: list = field(default_factory=list)  # (name, kept path, ignored path)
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
        idx, report, seen = cls(), IndexReport(), {}
        for root in roots:
            root = Path(root)
            if not root.is_dir():
                continue
            for md in sorted(root.glob("*/SKILL.md")):
                try:
                    skill = load_skill(md)
                except SkillParseError as e:
                    report.skipped.append((str(md), e.reason if not e.line else f"line {e.line}: {e.reason}"))
                    continue
                if skill.name in seen:
                    report.duplicates.append((skill.name, seen[skill.name], str(md)))
                    continue
                seen[skill.name] = str(md)
                report.warnings += [(str(md), w) for w in skill.warnings]
                idx.model.add(skill_fields(skill))
                idx.entries.append({"name": skill.name, "description": skill.description, "path": str(md)})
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
