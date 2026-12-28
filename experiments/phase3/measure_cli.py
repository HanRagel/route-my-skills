"""Time a whole command from outside, Python start included, on a catalog written to disk as SKILL.md folders.

Usage: python measure_cli.py <catalog_json> <work_dir> <out_json> <label>=<python_exe> [...]
Each interpreter runs `rms route` 100 times after 5 warm-up runs, over the short EN/TR requests in turn. `rms.exe`
next to an interpreter is timed too. The package is read from src/ through PYTHONPATH. No setting is chosen.
"""
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from route_my_skills.index import SkillIndex  # noqa: E402

RUNS, WARMUP = 100, 5


def write_catalog(catalog, folder):
    for s in json.loads(Path(catalog).read_text(encoding="utf-8"))["skills"]:
        d = folder / s["name"]
        d.mkdir(parents=True, exist_ok=True)
        text = f"---\nname: {s['name']}\ndescription: {json.dumps(s['description'], ensure_ascii=False)}\n---\n{s['body']}\n"
        (d / "SKILL.md").write_text(text, encoding="utf-8")


def main():
    catalog, work, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    skills, index = work / "skills", work / "index.db"
    if not skills.is_dir():
        write_catalog(catalog, skills)
    idx, report = SkillIndex.build([skills])
    idx.save(index)
    idx.close()
    items = json.loads((ROOT / "experiments" / "phase1" / "short_en_tr.json").read_text(encoding="utf-8"))["items"]
    texts = [i[lang] for i in items for lang in ("en", "tr")]
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "RMS_HOME": str(work)}
    res = {"platform": platform.platform(), "skills": report.indexed, "runs": RUNS, "results": {}}
    for arg in sys.argv[4:]:
        label, exe = arg.split("=", 1)
        commands = {label: [exe, "-m", "route_my_skills"]}
        if Path(exe).with_name("rms.exe").is_file():
            commands[label + " rms.exe"] = [str(Path(exe).with_name("rms.exe"))]
        commands[label + " bare start"] = [exe, "-c", "pass"]
        for name, cmd in commands.items():
            ms, answered = [], 0
            for i in range(WARMUP + RUNS):
                extra = [] if "bare" in name else ["route", texts[i % len(texts)]]
                t = time.perf_counter()
                p = subprocess.run(cmd + extra, capture_output=True, env=env)
                ms.append(1000 * (time.perf_counter() - t))
                if p.returncode:
                    raise SystemExit(f"{name}: exit {p.returncode}: {p.stderr[-500:]!r}")
                answered += bool(p.stdout.strip())
            ms = ms[WARMUP:]
            res["results"][name] = {**{f"p{q}": round(float(np.percentile(ms, q)), 1) for q in (50, 95)},
                                    "max": round(max(ms), 1), "answered": f"{answered}/{WARMUP + RUNS}"}
            print(name, res["results"][name], flush=True)
    out.write_text(json.dumps(res, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
