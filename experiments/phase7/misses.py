"""Why did the router arm miss 9 of 30 requests? Post-hoc and descriptive: no calls, no setting is chosen here.

Usage: python misses.py <catalog_json> <work_dir> <out_json>
<catalog_json> comes from experiments/phase0/select_catalog.py with size 3000. The raw outputs of the trial are not in the
repository, so the suggestions are computed again with the same code and skills. Two checks: the hash of the catalog's names
(gate_manifest.json), and the candidates that the trial recorded for its search_skills calls.
"""
import hashlib
import json
import sys
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE.parent / "phase0")]
from route_my_skills.hook import MAX_SKILLS, request_text  # noqa: E402
from route_my_skills.index import SkillIndex  # noqa: E402
from route_my_skills.search import open_index, search  # noqa: E402
from route_my_skills.skillmd import SkillParseError, load_skill  # noqa: E402
from setup_pilot import skill_md  # noqa: E402


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def group(correct, rank, searched):
    offered = rank is not None and rank <= MAX_SKILLS
    if correct:
        return "opened, was suggested" if offered else "opened after search_skills" if searched else "opened, not suggested"
    return "missed, was suggested" if offered else "missed, not suggested"


def main(catalog, work, target):
    skills, broken = [], []
    for s in sorted(read(catalog)["skills"], key=lambda s: s["name"]):
        f = Path(work) / "library" / s["name"] / "SKILL.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(skill_md(s), encoding="utf-8")
        try:
            skills.append(load_skill(f))
        except SkillParseError:
            broken.append(s["name"])
    names = "\n".join(sorted([s.name for s in skills] + broken))
    want = read(HERE.parent / "phase0" / "gate_manifest.json")["catalog"]["sha256_sorted_names"]
    if hashlib.sha256(names.encode()).hexdigest() != want:
        raise SystemExit("this is not the catalog of the trial")
    built = SkillIndex.from_skills(skills)
    built.save(Path(work) / "index.db")
    built.close()

    answers = {a["id"]: a for a in read(HERE / "results" / "native.json")["answers"] if a["arm"] == "router"}
    rows, same = [], []
    with closing(open_index(Path(work) / "index.db")) as db:
        for p in read(HERE / "native_prompts.json")["prompts"]:
            a = answers[p["id"]]
            same += [[h[0] for h in search(db, s["query"], MAX_SKILLS)] == s["candidates"] for s in a["searches"]]
            ranked = [h[0] for h in search(db, request_text(p["text"]), len(skills))]
            ranks = {n: ranked.index(n) + 1 if n in ranked else None for n in (p["target"], *p["accepted"])}
            best = min((r for r in ranks.values() if r), default=None)
            rows.append({"id": p["id"], "lang": p["lang"], "target": p["target"], "target_rank": ranks[p["target"]],
                         "best_rank_with_twins": best, "suggested": ranked[:MAX_SKILLS], "opened": a["opened"],
                         "failed_loads": a["failed_loads"], "group": group(a["correct"], best, a["searches"])})
    counts = {}
    for r in rows:
        counts.setdefault(r["group"], {"tr": 0, "en": 0})[r["lang"]] += 1
    res = {"skills": len(skills), "recorded_searches_reproduced": f"{sum(same)}/{len(same)}", "groups": counts, "rows": rows}
    Path(target).write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:4])
