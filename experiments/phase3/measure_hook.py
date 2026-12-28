"""Time an installed hook from outside, Python start included, and size its suggestions.

Usage: python measure_hook.py <settings_json> <out_json> [<text_file>]
Runs the exact command and arguments that `rms install` wrote, without a shell, as Claude Code does for entries with
`args`, over the short EN/TR requests in turn (200 runs after 5 warm-up
runs). With a text file, the message is that file instead: a long paste. No setting is chosen here.
Tokens are estimated as characters / 4; no tokeniser is used, and paths may cost more than that.
"""
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
WARMUP = 5


def spread(values, digits):
    return {**{f"p{q}": round(float(np.percentile(values, q)), digits) for q in (50, 95)}, "max": round(max(values), digits)}


def main():
    groups = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["hooks"]["UserPromptSubmit"]
    entry = next(h for g in groups for h in g["hooks"] if any("_hook_entry.py" in a for a in h.get("args", [])))
    cmd, runs = [entry["command"], *entry["args"]], 200
    items = json.loads((ROOT / "experiments" / "phase1" / "short_en_tr.json").read_text(encoding="utf-8"))["items"]
    texts = [i[lang] for i in items for lang in ("en", "tr")]
    if len(sys.argv) > 3:
        texts = [Path(sys.argv[3]).read_text(encoding="utf-8")]
    ms, bare, chars, silent = [], [], [], 0
    for i in range(WARMUP + runs):
        stdin = json.dumps({"session_id": "s", "transcript_path": "", "cwd": "", "permission_mode": "default",
                            "hook_event_name": "UserPromptSubmit", "prompt": texts[i % len(texts)]}).encode()
        t = time.perf_counter()
        p = subprocess.run(cmd, input=stdin, capture_output=True)
        ms.append(1000 * (time.perf_counter() - t))
        if p.returncode or p.stderr:
            raise SystemExit(f"exit {p.returncode}: {p.stderr[-500:]!r}")
        if p.stdout:
            chars.append(len(json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"]))
        else:
            silent += 1
        t = time.perf_counter()
        subprocess.run([cmd[0], "-I", "-S", "-c", "pass"], capture_output=True)
        bare.append(1000 * (time.perf_counter() - t))
    res = {"platform": platform.platform(), "store_python": "windowsapps" in cmd[0].lower(), "log": cmd[-1].endswith(".jsonl"),
           "runs": runs, "message_chars": spread([len(t) for t in texts], 0), "hook_ms": spread(ms[WARMUP:], 1), "bare_python_start_ms": spread(bare[WARMUP:], 1),
           "silent": silent, "suggestion_chars": spread(chars, 0),
           "suggestion_tokens_estimate": spread([c / 4 for c in chars], 0)}
    Path(sys.argv[2]).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
