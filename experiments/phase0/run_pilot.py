"""Run the phase 0 pilot: every prompt once in each condition, one `claude -p` call per run, no retries.

Usage: python -I run_pilot.py <work_dir> <prompts_json> <out_dir> [--dry-run]
"""
import json, shutil, subprocess, sys, time
from pathlib import Path

CONDITIONS = ("A", "B", "C")


def command(work, cond, debug_file):
    exe = shutil.which("claude")
    cmd = [exe, "-p", "--output-format", "stream-json", "--verbose", "--restricted", "--strict-mcp-config",
           "--no-session-persistence", "--settings", str(work / f"settings_{cond}.json"),
           "--disallowedTools", "Write", "Edit", "NotebookEdit", "--debug-file", str(debug_file)]
    if cond == "C":
        cmd += ["--add-dir", str(work / "library")]
    return cmd


def main():
    work, prompts, out = Path(sys.argv[1]).resolve(), json.load(open(sys.argv[2], encoding="utf-8"))["prompts"], Path(sys.argv[3])
    dry = "--dry-run" in sys.argv
    out.mkdir(parents=True, exist_ok=True)
    runs = [(p, c) for p in prompts for c in CONDITIONS]
    print(f"{len(runs)} claude -p calls planned")
    for p, cond in runs:
        cwd = work / ("proj_library" if cond == "C" else "proj_native")
        stem = out / f"{p['id']}_{cond}"
        cmd = command(work, cond, stem.with_suffix(".debug.log"))
        if dry:
            print(cwd, " ".join(cmd[1:]))
            continue
        t = time.perf_counter()
        try:
            r = subprocess.run(cmd, cwd=cwd, input=p["text"].encode("utf-8"), capture_output=True, timeout=300)
            rc, stdout, stderr = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired as e:
            rc, stdout, stderr = "timeout", e.stdout or b"", e.stderr or b""
        stem.with_suffix(".jsonl").write_bytes(stdout)
        stem.with_suffix(".stderr.txt").write_bytes(stderr)
        print(f"{p['id']} {cond} rc={rc} {time.perf_counter() - t:.0f}s", flush=True)


if __name__ == "__main__":
    main()
