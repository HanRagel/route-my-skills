"""Tests for the pre-registered gate analysis (experiments/phase0/analyse_gate.py), on synthetic data only."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments" / "phase0"))
import analyse_gate as g  # noqa: E402


def rows(pairs, conds="AC"):
    """pairs: list of (A, C) successes per prompt; first half normal, second half hard."""
    out = []
    for i, pair in enumerate(pairs):
        kind = "normal" if i < len(pairs) / 2 else "hard"
        for cond, s in zip("AC", pair):
            if cond in conds:
                out.append({"id": f"g{i:02d}", "cond": cond, "kind": kind, "success": s})
    return out


def test_mcnemar_known_values():
    assert g.mcnemar_exact(6, 0) == 0.03125
    assert g.mcnemar_exact(7, 0) == 0.015625
    assert abs(g.mcnemar_exact(8, 1) - 0.0390625) < 1e-12
    assert g.mcnemar_exact(0, 0) == 1.0
    assert g.mcnemar_exact(3, 5) == g.mcnemar_exact(5, 3)


def test_min_significant_difference_at_both_looks():
    assert g.min_significant_difference(30, 0.025) == (7, 7 / 30)
    assert g.min_significant_difference(60, 0.025) == (7, 7 / 60)


def test_z_quantiles():
    assert abs(g.z_for(0.95) - 1.959964) < 1e-5
    assert abs(g.z_for(0.975) - 2.241403) < 1e-5


def test_newcombe_contains_estimate_and_is_antisymmetric():
    lo, hi = g.newcombe_paired(10, 8, 2, 10)
    d = (8 - 2) / 30
    assert lo < d < hi
    lo2, hi2 = g.newcombe_paired(10, 2, 8, 10)
    assert abs(lo + hi2) < 1e-9 and abs(hi + lo2) < 1e-9


def test_newcombe_no_discordance_brackets_zero():
    lo, hi = g.newcombe_paired(15, 0, 0, 15)
    assert lo < 0 < hi


def test_go_with_seven_zero():
    pairs = [(False, True)] * 7 + [(True, True)] * 13 + [(False, False)] * 10
    res = g.decide(rows(pairs), 1)
    assert res["significant"] and res["outcome"] == "go"


def test_six_zero_is_not_significant():
    pairs = [(False, True)] * 6 + [(True, True)] * 14 + [(False, False)] * 10
    res = g.decide(rows(pairs), 1)
    assert not res["significant"] and res["outcome"] == "inconclusive"


def test_stop_when_no_discordance():
    pairs = [(True, True)] * 15 + [(False, False)] * 15
    assert g.decide(rows(pairs), 1)["outcome"] == "stop"


def test_ceiling_flag_and_by_kind():
    pairs = [(True, True)] * 22 + [(False, False)] * 8
    res = g.decide(rows(pairs), 1)
    assert res["ceiling_effect"]
    assert res["by_kind"]["normal"]["A"] == {"n": 15, "successes": 15}
    assert res["by_kind"]["hard"]["A"] == {"n": 15, "successes": 7}


def test_interim_rule():
    stop = [(None, True)] * 18 + [(None, False)] * 12
    go = [(None, True)] * 19 + [(None, False)] * 11
    assert g.interim(rows(stop, conds="C"))["outcome"] == "stop_interim"
    assert g.interim(rows(go, conds="C"))["outcome"] == "continue_to_A"
