import pytest

from route_my_skills.skillmd import SkillParseError, load_skill, parse_frontmatter


def fm(s):
    return parse_frontmatter(s)[0]


def test_plain_and_quoted_scalars():
    m = fm('---\nname: pdf-tools\ndescription: "Read PDFs. Use when: a .pdf file is given"\nother: \'it''s ok\'\n---\nbody')
    assert m["name"] == "pdf-tools"
    assert m["description"] == "Read PDFs. Use when: a .pdf file is given"


def test_multiline_plain_and_block_scalars():
    m = fm("---\ndescription: first line\n  second line\nlit: |\n  a\n  b\nfold: >-\n  x\n  y\n---\n")
    assert m["description"] == "first line second line"
    assert m["lit"] == "a\nb\n"
    assert m["fold"] == "x y"


def test_lists():
    m = fm("---\ntags: [a, 'b', \"c\"]\nitems:\n  - one\n  - two\n---\n")
    assert m["tags"] == ["a", "b", "c"] and m["items"] == ["one", "two"]


def test_nested_mapping_kept_as_raw_text():
    m = fm("---\nname: x\nmetadata:\n  version: 1\n  author: me\n---\n")
    assert "version: 1" in m["metadata"]


def test_body_is_returned():
    meta, body = parse_frontmatter("---\nname: x\ndescription: y\n---\n\n# Title\ntext\n")
    assert body == "# Title\ntext"


@pytest.mark.parametrize("text, reason", [
    ("no frontmatter", "no YAML frontmatter"),
    ("---\nname: x\n", "not closed"),
    ("---\nname: x\nname: y\n---\n", "duplicate key"),
    ('---\ndescription: "unterminated\n---\n', "double-quoted"),
    ('---\ndescription: "bad \\q escape"\n---\n', "invalid escape"),
    ("---\ndescription: Use when: something\n---\n", "': '"),
    ("---\n  indented: x\n---\n", "indentation"),
    ("---\njust text\n---\n", "key: value"),
])
def test_broken_frontmatter_is_reported(text, reason):
    with pytest.raises(SkillParseError) as e:
        parse_frontmatter(text, "SKILL.md")
    assert reason in e.value.reason


def test_load_skill_falls_back_to_directory_name(tmp_path):
    d = tmp_path / "my-skill"
    d.mkdir()
    (d / "SKILL.md").write_text("---\ndescription: does things\n---\nbody", encoding="utf-8")
    s = load_skill(d / "SKILL.md")
    assert s.name == "my-skill" and s.description == "does things" and s.body == "body"


def test_load_skill_requires_description(tmp_path):
    d = tmp_path / "x"
    d.mkdir()
    (d / "SKILL.md").write_text("---\nname: x\n---\n", encoding="utf-8")
    with pytest.raises(SkillParseError, match="no description"):
        load_skill(d / "SKILL.md")
