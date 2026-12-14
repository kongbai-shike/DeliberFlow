from __future__ import annotations

import math

import pytest

from meeting.metrics import (
    combined_consensus,
    decide_status,
    distributional_consensus,
    js_divergence,
    mean_distribution,
    modal_option,
    movement_between,
    normalize_distribution,
    total_variation,
)

OPTIONS = ["A", "B", "C"]


def test_normalize_fixes_sum_and_missing():
    dist = normalize_distribution({"A": 2, "B": 1, "C": 0}, OPTIONS)
    assert dist["A"] == pytest.approx(2 / 3)
    assert sum(dist.values()) == pytest.approx(1.0)


def test_normalize_empty_is_uniform():
    dist = normalize_distribution(None, OPTIONS)
    assert all(value == pytest.approx(1 / 3) for value in dist.values())


def test_normalize_ignores_negative_and_nan():
    dist = normalize_distribution({"A": -1, "B": float("nan"), "C": 3}, OPTIONS)
    assert dist["C"] == pytest.approx(1.0)


def test_js_bounds_and_zero_for_identical():
    p = {"A": 0.7, "B": 0.2, "C": 0.1}
    assert js_divergence(p, p) == pytest.approx(0.0, abs=1e-9)
    assert js_divergence({"A": 1, "B": 0, "C": 0}, {"A": 0, "B": 1, "C": 0}) == pytest.approx(1.0)


def test_distributional_consensus_identical_is_one():
    p = {"A": 0.6, "B": 0.3, "C": 0.1}
    q = {"A": 0.2, "B": 0.5, "C": 0.3}
    assert distributional_consensus([p, p, p], OPTIONS) == pytest.approx(1.0)
    assert distributional_consensus([p], OPTIONS) == pytest.approx(1.0)
    # 分歧越大，共识越低
    assert distributional_consensus([p, q], OPTIONS) < distributional_consensus([p, p, q], OPTIONS)


def test_mean_distribution():
    mid = mean_distribution(
        [{"A": 1, "B": 0, "C": 0}, {"A": 0, "B": 1, "C": 0}], OPTIONS
    )
    assert mid["A"] == pytest.approx(0.5)
    assert mid["B"] == pytest.approx(0.5)


def test_total_variation_symmetry():
    p = {"A": 0.8, "B": 0.2, "C": 0}
    q = {"A": 0.2, "B": 0.5, "C": 0.3}
    assert total_variation(p, q) == pytest.approx(total_variation(q, p))
    assert total_variation(p, p) == pytest.approx(0.0)


def test_movement_first_round_is_one():
    current = {"a": {"A": 0.5, "B": 0.5, "C": 0}}
    assert movement_between(None, current) == pytest.approx(1.0)
    previous = {"a": {"A": 1, "B": 0, "C": 0}}
    assert movement_between(previous, current) == pytest.approx(0.5)


def test_modal_option():
    option, prob = modal_option({"A": 0.2, "B": 0.7, "C": 0.1})
    assert option == "B"
    assert prob == pytest.approx(0.7)


def test_combined_consensus_is_geometric():
    assert combined_consensus(1.0, 1.0) == pytest.approx(1.0)
    assert combined_consensus(0.9, 0.9) == pytest.approx(0.9)
    assert combined_consensus(0.4, 0.8, 0.5) == pytest.approx(math.sqrt(0.32))
    # 选项一致但条件对立：不能被算成高共识
    assert combined_consensus(0.99, 0.62, 0.5) < 0.8
    # 任一路径塌陷都会拉低综合分
    assert combined_consensus(1.0, 0.0, 0.35) < 0.05


def _history(rounds):
    return [
        {"round": i, "consensus": c, "movement": m} for i, (c, m) in enumerate(rounds)
    ]


def test_decide_converged():
    history = _history([(0.5, 1.0), (0.7, 0.3), (0.82, 0.05), (0.85, 0.04)])
    assert decide_status(history, 5, 0.78, 0.06) == "converged"


def test_decide_deadlock():
    history = _history([(0.4, 1.0), (0.45, 0.05), (0.46, 0.02)])
    assert decide_status(history, 5, 0.78, 0.06) == "deadlock"


def test_decide_stable_partial():
    history = _history([(0.5, 1.0), (0.66, 0.05), (0.68, 0.03)])
    assert decide_status(history, 5, 0.78, 0.06) == "stable_partial"


def test_decide_max_rounds():
    history = _history([(0.5, 1.0), (0.6, 0.2), (0.64, 0.1)])
    assert decide_status(history, 3, 0.78, 0.06) == "max_rounds"


def test_decide_max_rounds_counts_held_rounds():
    # round 是 0 基下标：持有 1 轮（round=0）就该在 max_rounds=1 时停下
    assert decide_status(_history([(0.5, 1.0)]), 1, 0.78, 0.06) == "max_rounds"
    # 持有 2 轮（round=0,1）在 max_rounds=2 时停下，不多跑一轮
    history = _history([(0.5, 1.0), (0.6, 0.25)])
    assert decide_status(history, 2, 0.78, 0.06) == "max_rounds"
    assert decide_status(history, 3, 0.78, 0.06) == "continue"


def test_decide_continue():
    history = _history([(0.5, 1.0), (0.6, 0.25)])
    assert decide_status(history, 5, 0.78, 0.06) == "continue"
