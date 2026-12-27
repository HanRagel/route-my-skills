"""Tests for the pre-registered gate analysis (experiments/phase0/analyse_gate.py), on synthetic data only."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments" / "phase0"))
import analyse_gate as g  # noqa: E402


def rows(pairs):
    """pairs: list of (A, B, C) successes per prompt."""
    out = []
    for i, (a, b, c) in enumerate(pairs):
        for cond, s in zip("ABC", (a, b, c)):
            out.append({"id": f"g{i:02d}", "cond": cond, "success": s})
    return out


def test_mcnemar_known_values():
    assert g.mcnemar_exact(6, 0) == 0.03125
    assert g.mcnemar_exact(7, 0) == 0.015625
    assert abs(g.mcnemar_exact(8, 1) - 0.0390625) < 1e-12
    assert g.mcnemar_exact(0, 0) == 1.0
    assert g.mcnemar_exact(3, 5) == g.mcnemar_exact(5, 3)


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


def test_go_when_large_effect_in_B():
    # A fails, B succeeds on 9 prompts; all else equal. B: 9-0 -> p = 0.0039 < 0.0125
    pairs = [(False, True, False)] * 9 + [(True, True, True)] * 6 + [(False, False, False)] * 15
    res = g.decide(rows(pairs), 1)
    assert res["modes"]["B"]["go"] and res["outcome"] == "go" and res["go_modes"] == ["B"]
    assert not res["modes"]["C"]["go"]


def test_seven_zero_is_not_enough_for_the_first_holm_step():
    # 7-0 gives p = 0.0156: fails the first Holm step (0.0125) when the other mode has no effect
    pairs = [(False, True, False)] * 7 + [(False, False, False)] * 23
    res = g.decide(rows(pairs), 1)
    assert not res["modes"]["B"]["holm_significant"]


def test_stop_when_no_discordance():
    pairs = [(True, True, True)] * 15 + [(False, False, False)] * 15
    res = g.decide(rows(pairs), 1)
    assert res["outcome"] == "stop"


def test_inconclusive_for_moderate_effect():
    pairs = [(False, True, True)] * 5 + [(True, True, True)] * 10 + [(False, False, False)] * 15
    res = g.decide(rows(pairs), 1)
    assert res["outcome"] == "inconclusive"


def test_ceiling_flag():
    pairs = [(True, True, True)] * 22 + [(False, False, False)] * 8
    assert g.decide(rows(pairs), 1)["ceiling_effect"]
