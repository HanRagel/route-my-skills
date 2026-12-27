"""Run a fixed list of `claude -p` calls (one per run, no retries) with the shared phase 0 harness.

Usage: python -I run_calls.py <work_dir> <prompts_json> <out_dir> <plan> [--max-cost USD] [--dry-run]
plan: "perm"   -> the permission trial: perm_trial prompt in condition C, without (C_norule) and with (C) the read rule
      "pilot2" -> every prompt in conditions A, B and C
      "gate-C" -> gate prompts in condition C only (30 calls; Sapma 4: C runs first, interim rule)
      "gate-A" -> gate prompts in condition A only (30 calls; only after the interim rule passes and the user approves)
--max-cost: stop before the next call once the CLI-reported total cost of this run reaches USD.
"""
import json, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir
from harness import clean_env, command  # noqa: E402


def runs_for(plan, data):
    if plan == "perm":
        p = data["perm_trial"]
        return [(p, "C_norule"), (p, "C")]
    if plan == "pilot2":
        return [(p, c) for p in data["prompts"] for c in ("A", "B", "C")]
    if plan in ("gate-C", "gate-A"):
        return [(p, plan[-1]) for p in data["prompts"]]
    raise SystemExit(f"unknown plan {plan}")


def main():
    work, data, out, plan = Path(sys.argv[1]).resolve(), json.load(open(sys.argv[2], encoding="utf-8")), Path(sys.argv[3]), sys.argv[4]
    out.mkdir(parents=True, exist_ok=True)
    runs = runs_for(plan, data)
    print(f"{len(runs)} claude -p calls planned")
    cap = float(sys.argv[sys.argv.index("--max-cost") + 1]) if "--max-cost" in sys.argv else None
    spent = 0.0
    for p, cond in runs:
        if cap is not None and spent >= cap:
            print(f"stopped: cost {spent:.2f} reached the cap {cap:.2f}; remaining calls not made", flush=True)
            break
        cwd = work / ("proj_native" if cond in ("A", "B") else "proj_library")
        stem = out / f"{p['id']}_{cond}"
        cmd = command(work / "harness" / f"settings_{cond}.json", stem.with_suffix(".debug.log"))
        if "--dry-run" in sys.argv:
            print(cwd.name, cond, " ".join(cmd[1:]))
            continue
        t = time.perf_counter()
        try:
            r = subprocess.run(cmd, cwd=cwd, input=p["text"].encode("utf-8"), capture_output=True, env=clean_env(), timeout=300)
            rc, so, se = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired as e:
            rc, so, se = "timeout", e.stdout or b"", e.stderr or b""
        stem.with_suffix(".jsonl").write_bytes(so)
        stem.with_suffix(".stderr.txt").write_bytes(se)
        cost = 0.0
        for line in so.decode("utf-8", "replace").splitlines():
            if '"total_cost_usd"' in line:
                try:
                    e = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if e.get("type") == "result":
                    cost = e.get("total_cost_usd") or 0.0
        spent += cost
        print(f"{p['id']} {cond} rc={rc} {time.perf_counter() - t:.0f}s ${cost:.3f} total ${spent:.2f}", flush=True)


if __name__ == "__main__":
    main()
