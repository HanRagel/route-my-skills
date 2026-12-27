"""Run the exploratory scale probe (PLAN §5.0): condition A only, one call per prompt, no retries.

Usage: python -I run_scale.py <work_dir> <prompts_json> <out_dir> [--only ID[,ID...]] [--dry-run]
Kept separate from run_calls.py so that the gate files listed in gate_manifest.json stay unchanged.
"""
import json, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir
from harness import clean_env, command  # noqa: E402


def main():
    work, out = Path(sys.argv[1]).resolve(), Path(sys.argv[3])
    prompts = json.load(open(sys.argv[2], encoding="utf-8"))["prompts"]
    if "--only" in sys.argv:
        keep = set(sys.argv[sys.argv.index("--only") + 1].split(","))
        prompts = [p for p in prompts if p["id"] in keep]
    out.mkdir(parents=True, exist_ok=True)
    print(f"{len(prompts)} claude -p calls planned (condition A)")
    for p in prompts:
        stem = out / f"{p['id']}_A"
        cmd = command(work / "harness" / "settings_A.json", stem.with_suffix(".debug.log"))
        if "--dry-run" in sys.argv:
            print(p["id"], " ".join(cmd[1:]))
            continue
        t = time.perf_counter()
        try:
            r = subprocess.run(cmd, cwd=work / "proj_native", input=p["text"].encode("utf-8"),
                               capture_output=True, env=clean_env(), timeout=300)
            rc, so, se = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired as e:
            rc, so, se = "timeout", e.stdout or b"", e.stderr or b""
        stem.with_suffix(".jsonl").write_bytes(so)
        stem.with_suffix(".stderr.txt").write_bytes(se)
        print(f"{p['id']} A rc={rc} {time.perf_counter() - t:.0f}s", flush=True)


if __name__ == "__main__":
    main()
