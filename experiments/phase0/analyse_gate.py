"""Pre-registered analysis of the phase 0 gate (PLAN §5.0, Sapma 4). Written before the gate run; do not change after.

Usage:
  python -I analyse_gate.py interim <runs_summary_json> [<out_json>]   after the C round only
  python -I analyse_gate.py final <runs_summary_json> <look: 1 or 2> [<out_json>]
<runs_summary_json> is the output of check_runs.py: one row per (prompt id, condition) with "success" and "kind".

Rules (PLAN §5.0, Sapma 4):
- One comparison: C (library + oracle suggestion) against A (native listing, no hook), paired by prompt;
  exact two-sided McNemar test on the discordant pairs. No Holm correction (one comparison).
- Two looks (n=30, then n=60 only with the user's approval): alpha 0.025 per look (Bonferroni over looks).
- Confidence interval for the paired difference C - A: Newcombe hybrid score (method 10), 97.5 %.
- Go: significant at 0.025 and observed difference >= +0.15.
- Stop: CI upper bound < +0.15.
- Inconclusive: neither.
- Interim stop (before A is run): C successes <= 18 of 30 -> stop, do not run A, redesign the suggestion.
- Ceiling: report when A's success rate >= 0.70.
- Every result is also reported separately for normal and hard targets (descriptive only; no test).
"""
import json, math, sys
from math import comb

ALPHA = {1: 0.025, 2: 0.025}
CI_LEVEL = 0.975
MIN_EFFECT = 0.15
CEILING = 0.70
INTERIM_MAX_FAIL = 18  # C successes at or below this (of 30) stop the gate before A is run


def mcnemar_exact(b, c):
    """Two-sided exact McNemar p-value from discordant counts b (treatment only) and c (control only)."""
    n = b + c
    if n == 0:
        return 1.0
    k = max(b, c)
    tail = sum(comb(n, i) for i in range(k, n + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def min_significant_difference(n, alpha):
    """Smallest net discordance k (k-0 discordant pairs) out of n pairs with p < alpha, and k / n."""
    for k in range(1, n + 1):
        if mcnemar_exact(k, 0) < alpha:
            return k, k / n
    return None, None


def z_for(level):
    """Two-sided normal quantile for a confidence level, by bisection on erf (no SciPy)."""
    lo, hi = 0.0, 10.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if math.erf(mid / math.sqrt(2)) < level:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def wilson(x, n, z):
    if n == 0:
        return 0.0, 1.0
    p = x / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def newcombe_paired(n11, n10, n01, n00, level=CI_LEVEL):
    """Newcombe (1998) method 10 interval for p_treatment - p_control with paired binary data.
    n10: treatment success, control failure; n01: treatment failure, control success."""
    n = n11 + n10 + n01 + n00
    z = z_for(level)
    p1, p2 = (n11 + n10) / n, (n11 + n01) / n
    l1, u1 = wilson(n11 + n10, n, z)
    l2, u2 = wilson(n11 + n01, n, z)
    a = (n11 + n10) * (n01 + n00) * (n11 + n01) * (n10 + n00)
    b = n11 * n00 - n10 * n01
    if b > n / 2:
        c = b - n / 2
    elif b >= 0:
        c = 0.0
    else:
        c = b
    phi = c / math.sqrt(a) if a > 0 else 0.0
    d = p1 - p2
    lower = d - math.sqrt(max(0.0, (p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2))
    upper = d + math.sqrt(max(0.0, (u1 - p1) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2) + (p2 - l2) ** 2))
    return max(-1.0, lower), min(1.0, upper)


def table(rows):
    by = {}
    for r in rows:
        by.setdefault(r["id"], {"kind": r.get("kind")})[r["cond"]] = bool(r["success"])
    return by


def rate(by, cond, kind=None):
    ids = [i for i, v in by.items() if cond in v and (kind is None or v["kind"] == kind)]
    return {"n": len(ids), "successes": sum(by[i][cond] for i in ids)}


def interim(rows):
    by = table(rows)
    c = rate(by, "C")
    return {"C": c, "C_normal": rate(by, "C", "normal"), "C_hard": rate(by, "C", "hard"),
            "interim_max_fail": INTERIM_MAX_FAIL,
            "outcome": "stop_interim" if c["successes"] <= INTERIM_MAX_FAIL else "continue_to_A"}


def decide(rows, look):
    by = table(rows)
    ids = sorted(i for i, v in by.items() if "A" in v and "C" in v)
    missing = sorted(set(by) - set(ids))
    n = len(ids)
    n11 = sum(by[i]["C"] and by[i]["A"] for i in ids)
    n10 = sum(by[i]["C"] and not by[i]["A"] for i in ids)
    n01 = sum(not by[i]["C"] and by[i]["A"] for i in ids)
    n00 = n - n11 - n10 - n01
    diff = (n10 - n01) / n
    lo, hi = newcombe_paired(n11, n10, n01, n00)
    p = mcnemar_exact(n10, n01)
    significant = p < ALPHA[look]
    go = significant and diff >= MIN_EFFECT
    stop = hi < MIN_EFFECT
    a_rate = sum(by[i]["A"] for i in ids) / n
    k, d = min_significant_difference(n, ALPHA[look])
    return {"look": look, "alpha": ALPHA[look], "n_pairs": n, "missing_or_incomplete": missing,
            "n11": n11, "n10_C_only": n10, "n01_A_only": n01, "n00": n00,
            "A_rate": a_rate, "C_rate": (n11 + n10) / n, "diff": diff, "ci_level": CI_LEVEL, "ci": [lo, hi],
            "p_mcnemar": p, "significant": significant,
            "min_significant": {"net_discordant": k, "difference": d},
            "ceiling_effect": a_rate >= CEILING,
            "by_kind": {kd: {"A": rate(by, "A", kd), "C": rate(by, "C", kd)} for kd in ("normal", "hard")},
            "outcome": "go" if go else ("stop" if stop else "inconclusive")}


def main():
    mode, rows = sys.argv[1], json.load(open(sys.argv[2], encoding="utf-8"))
    if mode == "interim":
        res, out = interim(rows), (sys.argv[3] if len(sys.argv) > 3 else None)
    else:
        res, out = decide(rows, int(sys.argv[3])), (sys.argv[4] if len(sys.argv) > 4 else None)
    text = json.dumps(res, indent=1)
    if out:
        open(out, "w", encoding="utf-8").write(text)
    print(text)


if __name__ == "__main__":
    main()
