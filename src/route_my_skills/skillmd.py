"""Parse SKILL.md files: YAML frontmatter (a small, strict subset) and the Markdown body.

Only the standard library is used. The frontmatter subset covers what skill files use in practice:
top-level `key: value` pairs, plain / single-quoted / double-quoted scalars, block scalars (`|`, `>`, with
`-`/`+` chomping), flow lists (`[a, b]`), block lists (`- item`) and nested mappings, which are kept as raw text.
Anything outside the subset raises SkillParseError with a line number, so broken skills are reported, not
silently dropped.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*:(?:\s+(.*))?$")
DQ_ESCAPES = {"0": "\0", "a": "\a", "b": "\b", "t": "\t", "\t": "\t", "n": "\n", "v": "\v", "f": "\f",
              "r": "\r", "e": "\x1b", " ": " ", '"': '"', "/": "/", "\\": "\\", "N": "\x85", "_": "\xa0"}


class SkillParseError(ValueError):
    def __init__(self, path, line, reason):
        self.path, self.line, self.reason = path, line, reason
        super().__init__(f"{path}: line {line}: {reason}" if line else f"{path}: {reason}")


@dataclass
class Skill:
    name: str
    description: str
    path: Path
    when_to_use: str = ""
    body: str = ""
    meta: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)


def _double_quoted(s, path, line):
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "\\":
            if i + 1 >= len(s):
                raise SkillParseError(path, line, "dangling backslash in double-quoted string")
            n = s[i + 1]
            if n in DQ_ESCAPES:
                out.append(DQ_ESCAPES[n]); i += 2
            elif n in "xuU":
                width = {"x": 2, "u": 4, "U": 8}[n]
                hexs = s[i + 2:i + 2 + width]
                if len(hexs) != width or not all(h in "0123456789abcdefABCDEF" for h in hexs):
                    raise SkillParseError(path, line, f"bad \\{n} escape in double-quoted string")
                out.append(chr(int(hexs, 16))); i += 2 + width
            else:
                raise SkillParseError(path, line, f"invalid escape \\{n} in double-quoted string")
        else:
            out.append(c); i += 1
    return "".join(out)


def _flow_join(lines):
    """Fold multi-line quoted or plain scalars: line breaks become spaces, blank lines become newlines."""
    parts, para = [], []
    for ln in lines:
        if ln.strip() == "":
            parts.append(" ".join(para)); para = []
        else:
            para.append(ln.strip())
    parts.append(" ".join(para))
    return "\n".join(parts).strip()


def _block_scalar(indicator, lines, path, line):
    style, chomp = indicator[0], ""
    rest = indicator[1:]
    for ch in rest:
        if ch in "+-":
            chomp = ch
        elif not ch.isdigit():
            raise SkillParseError(path, line, f"bad block scalar indicator {indicator!r}")
    nonblank = [ln for ln in lines if ln.strip()]
    if not nonblank:
        return ""
    indent = min(len(ln) - len(ln.lstrip(" ")) for ln in nonblank)
    body = [ln[indent:] if ln.strip() else "" for ln in lines]
    if style == "|":
        text = "\n".join(body)
    else:  # folded
        out, prev_blank = [], True
        for ln in body:
            if ln == "":
                out.append("\n"); prev_blank = True
            elif ln.startswith((" ", "\t")):
                out.append(("" if prev_blank else "\n") + ln + "\n"); prev_blank = True
            else:
                out.append(ln if prev_blank else " " + ln); prev_blank = False
        text = "".join(out)
    stripped = text.rstrip("\n")
    if chomp == "+":
        trailing = 0
        for ln in reversed(lines):
            if ln.strip():
                break
            trailing += 1
        return stripped + "\n" * (1 + trailing)
    return stripped if chomp == "-" else stripped + "\n"


def _scalar(first, cont, path, line):
    """Parse a scalar that starts with `first` on the key line and continues on the indented lines `cont`."""
    if first.startswith(("|", ">")):
        return _block_scalar(first.split("#")[0].strip(), cont, path, line)
    if first.startswith('"'):
        raw = "\n".join([first] + cont)
        m = re.match(r'^"((?:[^"\\]|\\.)*)"\s*(#.*)?$', raw, re.S)
        if not m:
            raise SkillParseError(path, line, "unterminated or malformed double-quoted string")
        inner = _flow_join(m.group(1).split("\n")) if "\n" in m.group(1) else m.group(1)
        return _double_quoted(inner, path, line)
    if first.startswith("'"):
        raw = "\n".join([first] + cont)
        m = re.match(r"^'((?:[^']|'')*)'\s*(#.*)?$", raw, re.S)
        if not m:
            raise SkillParseError(path, line, "unterminated or malformed single-quoted string")
        return _flow_join(m.group(1).split("\n")).replace("''", "'")
    if first.startswith("["):
        raw = " ".join([first] + [c.strip() for c in cont]).split(" #")[0].strip()
        if not raw.endswith("]"):
            raise SkillParseError(path, line, "unterminated flow list")
        return [x.strip().strip("'\"") for x in raw[1:-1].split(",") if x.strip()]
    if first.startswith(("{", "&", "*", "!", "%", "@", "`")):
        raise SkillParseError(path, line, f"unsupported YAML construct starting with {first[0]!r}")
    text = _flow_join([first] + cont)
    text = re.sub(r"\s+#.*$", "", text)
    if ": " in text:
        raise SkillParseError(path, line, "plain scalar contains ': ' (quote the value)")
    return text


def parse_frontmatter(text, path="<string>"):
    """Return (meta, body). Raises SkillParseError on missing or malformed frontmatter."""
    text = text.lstrip("\ufeff")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise SkillParseError(path, 1, "no YAML frontmatter (file must start with '---')")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() in ("---", "..."))
    except StopIteration:
        raise SkillParseError(path, 1, "frontmatter is not closed with '---'") from None
    fm, body = lines[1:end], "\n".join(lines[end + 1:]).strip("\n")
    meta, i = {}, 0
    while i < len(fm):
        ln, lineno = fm[i], i + 2
        if not ln.strip() or ln.lstrip().startswith("#"):
            i += 1
            continue
        if "\t" in ln[: len(ln) - len(ln.lstrip())]:
            raise SkillParseError(path, lineno, "tab used for indentation")
        if ln[0] == " ":
            raise SkillParseError(path, lineno, "unexpected indentation")
        m = KEY_RE.match(ln.rstrip())
        if not m:
            raise SkillParseError(path, lineno, "expected 'key: value'")
        key, first = m.group(1), (m.group(2) or "").strip()
        j = i + 1
        while j < len(fm) and (not fm[j].strip() or fm[j][0] in " \t" or (first == "" and fm[j].startswith("- "))):
            j += 1
        cont = fm[i + 1:j]
        while cont and not cont[-1].strip() and not first.startswith(("|", ">")):
            cont.pop()
        if key in meta:
            raise SkillParseError(path, lineno, f"duplicate key {key!r}")
        if first == "" or first.startswith("#"):
            items = [c.strip() for c in cont if c.strip()]
            if items and all(c.startswith("- ") or c == "-" for c in items):
                meta[key] = [c[1:].strip().strip("'\"") for c in items]
            else:
                meta[key] = "\n".join(cont)  # nested mapping, kept as raw text
        else:
            meta[key] = _scalar(first, cont, path, lineno)
        i = j
    return meta, body


def _text(v):
    if isinstance(v, list):
        return " ".join(str(x) for x in v)
    return str(v or "").strip()


def load_skill(path):
    """Load <dir>/SKILL.md. The skill name is the frontmatter `name` or, failing that, the directory name."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as e:
        raise SkillParseError(path, 0, f"not valid UTF-8 ({e.reason})") from None
    meta, body = parse_frontmatter(text, path)
    warnings = []
    name = _text(meta.get("name")) or path.parent.name
    if not NAME_RE.match(name):
        warnings.append(f"name {name!r} is not lowercase letters, digits and hyphens")
    desc = _text(meta.get("description"))
    if not desc:
        raise SkillParseError(path, 0, "frontmatter has no description")
    return Skill(name=name, description=desc, path=path, when_to_use=_text(meta.get("when_to_use")),
                 body=body, meta=meta, warnings=warnings)
