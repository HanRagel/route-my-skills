"""Pre-registered analysis of the phase 0 gate (PLAN §5.0). Written before the gate run; do not change after.

Usage: python -I analyse_gate.py <runs_summary_json> <look: 1 or 2> [<out_json>]
<runs_summary_json> is the output of check_runs.py: one row per (prompt id, condition) with "success".

Rules (PLAN §5.0):
- Comparisons: B vs A and C vs A, paired by prompt; exact two-sided McNemar test on the discordant pairs.
- Multiple comparisons: Holm across the two modes. Family alpha per look: 0.025 (look 1, n=30; look 2, n=60).
- Confidence interval for each paired difference: Newcombe hybrid score (method 10), 97.5 % (Bonferroni over 2 modes).
- Go (per mode): Holm-significant and observed difference >= +0.15.
- Stop: for both modes, the CI upper bound < +0.15.
- Inconclusive: neither go nor stop.
- Ceiling: report when A's success rate >= 0.70.
"""
import json, math, sys
from math import comb

FAMILY_ALPHA = {1: 0.025, 2: 0.025}
CI_LEVEL = 0.975
MIN_EFFECT = 0.15
CEILING = 0.70


def mcnemar_exact(b, c):
    """Two-sided exact McNemar p-value from discordant counts b (treatment only) and c (control only)."""
    n = b + c
    if n == 0:
        return 1.0
    k = max(b, c)
    tail = sum(comb(n, i) for i in range(k, n + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def z_for(level):
    """Two-sided normal quantile for a confidence level, by bisection on erf (no SciPy)."""
    target = level
    lo, hi = 0.0, 10.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if math.erf(mid / math.sqrt(2)) < target:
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


def holm(pvalues, alpha):
    """Holm step-down: returns {name: rejected} for a dict of p-values."""
    order = sorted(pvalues, key=pvalues.get)
    m, rejected, still = len(order), {}, True
    for i, name in enumerate(order):
        still = still and pvalues[name] < alpha / (m - i)
        rejected[name] = still
    return rejected


def decide(rows, look):
    by = {}
    for r in rows:
        by.setdefault(r["id"], {})[r["cond"]] = bool(r["success"])
    ids = sorted(i for i, v in by.items() if all(c in v for c in "ABC"))
    missing = sorted(set(by) - set(ids))
    n = len(ids)
    a_rate = sum(by[i]["A"] for i in ids) / n
    modes, pvals = {}, {}
    for mode in "BC":
        n11 = sum(by[i][mode] and by[i]["A"] for i in ids)
        n10 = sum(by[i][mode] and not by[i]["A"] for i in ids)
        n01 = sum(not by[i][mode] and by[i]["A"] for i in ids)
        n00 = n - n11 - n10 - n01
        diff = (n10 - n01) / n
        lo, hi = newcombe_paired(n11, n10, n01, n00)
        pvals[mode] = mcnemar_exact(n10, n01)
        modes[mode] = {"n11": n11, "n10_mode_only": n10, "n01_A_only": n01, "n00": n00,
                       "rate": (n11 + n10) / n, "diff": diff, "ci_level": CI_LEVEL, "ci": [lo, hi],
                       "p_mcnemar": pvals[mode]}
    rej = holm(pvals, FAMILY_ALPHA[look])
    for mode in "BC":
        modes[mode]["holm_significant"] = rej[mode]
        modes[mode]["go"] = rej[mode] and modes[mode]["diff"] >= MIN_EFFECT
    go = [m for m in "BC" if modes[m]["go"]]
    stop = all(modes[m]["ci"][1] < MIN_EFFECT for m in "BC")
    outcome = "go" if go else ("stop" if stop else "inconclusive")
    return {"look": look, "family_alpha": FAMILY_ALPHA[look], "n_pairs": n, "missing_or_incomplete": missing,
            "A_rate": a_rate, "ceiling_effect": a_rate >= CEILING, "modes": modes,
            "outcome": outcome, "go_modes": go}


def main():
    rows = json.load(open(sys.argv[1], encoding="utf-8"))
    res = decide(rows, int(sys.argv[2]))
    text = json.dumps(res, indent=1)
    if len(sys.argv) > 3:
        open(sys.argv[3], "w", encoding="utf-8").write(text)
    print(text)


if __name__ == "__main__":
    main()
