import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "session_tokens", Path(__file__).parents[1] / "experiments" / "phase8" / "session_tokens.py")
st = importlib.util.module_from_spec(spec)
spec.loader.exec_module(st)


def test_listing_keeps_names_and_cuts_descriptions():
    skills = [{"name": "abcd", "description": "x" * 100}] * 10
    assert st.listing_chars(skills, 10_000) == (40, 1_000)
    assert st.listing_chars(skills, 140) == (40, 100)
    assert st.listing_chars(skills, 30) == (40, 0)


def test_cost_by_hand():
    # fixed: one write, two reads; per turn: three writes, 1 + 2 reads
    assert st.cost(10, 0, 5, 1, turns=3) == pytest.approx((50 + 20) / 1e6)
    assert st.cost(0, 10, 5, 1, turns=3) == pytest.approx((150 + 30) / 1e6)
    # an expiry at turn 2 turns that turn's read into a write
    assert st.cost(10, 0, 5, 1, turns=3, cold=(2,)) == pytest.approx((50 + 50 + 10) / 1e6)
    # a second request per turn reads everything held
    assert st.cost(10, 0, 5, 1, turns=2, requests=2) == pytest.approx((50 + 10 + 20) / 1e6)


def test_mean_context_and_break_even():
    assert st.mean_context(100, 10, turns=3) == 120
    points = [(10, 100), (20, 200), (30, 200)]
    assert st.break_even(points, 150) == 15
    assert st.break_even(points, 50) == 10
    assert st.break_even(points, 300) is None
