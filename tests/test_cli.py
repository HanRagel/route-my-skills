import json

from route_my_skills.cli import main


def write(root, name, desc, raw=None):
    d = root / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(raw or f"---\nname: {name}\ndescription: {desc}\n---\nbody\n", encoding="utf-8")


def test_index_and_route_end_to_end(tmp_path, capsys):
    skills = tmp_path / "skills"
    write(skills, "pdf-tools", "Extract text and tables from PDF files")
    write(skills, "git-commit", "Write conventional git commit messages")
    write(skills, "broken", "", raw="---\nname: broken\ndescription: Use when: x\n---\n")
    index = tmp_path / "index.db"
    assert main(["--index", str(index), "index", str(skills)]) == 0
    out = capsys.readouterr()
    assert "indexed 2 skills" in out.out
    assert "broken" in out.err and "1 skill(s) skipped" in out.err
    assert main(["--index", str(index), "route", "pull the tables out of this pdf", "--json"]) == 0
    hits = json.loads(capsys.readouterr().out)
    assert hits[0]["name"] == "pdf-tools"


def test_route_without_index(tmp_path, capsys):
    assert main(["--index", str(tmp_path / "none.db"), "route", "x"]) == 2
    assert "run `rms index` first" in capsys.readouterr().err


def test_first_folder_wins_and_shadowed_is_reported(tmp_path, capsys):
    a, b = tmp_path / "a", tmp_path / "b"
    write(a, "same", "first")
    write(b, "same", "second")
    main(["--index", str(tmp_path / "i.db"), "index", str(a), str(b)])
    err = capsys.readouterr().err
    assert "shadowed: 'same'" in err and str(b) in err


def test_personal_beats_project_whatever_the_order(tmp_path):
    from route_my_skills.index import SkillIndex
    personal, project = tmp_path / "home", tmp_path / "proj"
    write(project, "deploy", "project version")
    write(personal, "deploy", "personal version")
    idx, rep = SkillIndex.build([(project, "project"), (personal, "personal")])
    assert [e["description"] for e in idx.entries] == ["personal version"]
    assert rep.shadowed[0][2].startswith(str(project))


def test_piped_output_survives_a_legacy_code_page(tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path
    write(tmp_path / "skills", "invoice", "Fatura çıkarır, şablonu doldurur → 📄")
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
    base = [sys.executable, "-m", "route_my_skills", "--index", str(tmp_path / "i.db")]
    subprocess.run([*base, "index", str(tmp_path / "skills")], env=env, check=True)
    out = subprocess.run([*base, "route", "fatura"], env=env, check=True, capture_output=True).stdout
    assert "→ 📄" in out.decode("utf-8")


def test_body_is_searched_and_repeated_words_count_once(tmp_path):
    from route_my_skills.index import SkillIndex
    raw = "---\nname: {}\ndescription: {}\n---\n{}\n"
    write(tmp_path / "s", "alpha", "", raw=raw.format("alpha", "Generic helper", "Rotate kubernetes certificates"))
    write(tmp_path / "s", "beta", "", raw=raw.format("beta", "Another helper", "Bake bread"))
    built, _ = SkillIndex.build([tmp_path / "s"])
    built.save(tmp_path / "i.db")
    idx = SkillIndex.load(tmp_path / "i.db")
    once = idx.route("certificates")
    assert [e["name"] for e, _ in once] == ["alpha"]
    assert idx.route("certificates certificates") == once == built.route("certificates")
    idx.close()


def test_old_index_asks_for_a_rebuild(tmp_path, capsys):
    old = tmp_path / "i.db"
    old.write_text('{"version": 1, "entries": []}' * 100, encoding="utf-8")
    assert main(["--index", str(old), "route", "x"]) == 2
    assert "run `rms index` again" in capsys.readouterr().err
    write(tmp_path / "s", "pdf-tools", "Extract tables from PDF files")
    assert main(["--index", str(old), "index", str(tmp_path / "s")]) == 0
    assert main(["--index", str(old), "route", "pdf"]) == 0
