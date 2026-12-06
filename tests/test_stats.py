"""Ferramentas estatísticas: percentil, bootstrap, encolhimento e entropia."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from retail_growth.stats import (
    benjamini_hochberg,
    bootstrap_ratio_ci,
    bootstrap_ratio_test,
    entropy_weights,
    kruskal_h,
    percentile_rank,
    robust_z,
    shrink_toward,
)


def test_percentile_rank_endpoints() -> None:
    result = percentile_rank(pd.Series([1.0, 2.0, 3.0]))
    assert result.tolist() == [0.0, 50.0, 100.0]


def test_percentile_rank_handles_ties() -> None:
    result = percentile_rank(pd.Series([1.0, 1.0, 2.0]))
    assert result.iloc[0] == result.iloc[1]
    assert result.iloc[2] == 100.0


def test_percentile_rank_single_value_is_neutral() -> None:
    assert percentile_rank(pd.Series([42.0])).iloc[0] == 50.0


def test_percentile_rank_keeps_nan() -> None:
    result = percentile_rank(pd.Series([1.0, np.nan, 3.0]))
    assert np.isnan(result.iloc[1])


def test_robust_z_is_resistant_to_outliers() -> None:
    values = pd.Series([1.0, 2.0, 2.0, 3.0, 2.0, 1000.0])
    z = robust_z(values)
    assert z.iloc[-1] > 3.5
    assert z.iloc[:4].abs().max() < 3.5


def test_bootstrap_is_deterministic_and_brackets_the_point() -> None:
    current = np.array([110.0, 220.0, 330.0, 90.0])
    previous = np.array([100.0, 200.0, 300.0, 100.0])
    first = bootstrap_ratio_ci(current, previous, n_boot=500, seed=7)
    second = bootstrap_ratio_ci(current, previous, n_boot=500, seed=7)
    assert first == second
    assert first["low"] <= first["point"] <= first["high"]


def test_bootstrap_empty_input_is_nan() -> None:
    result = bootstrap_ratio_ci(np.array([]), np.array([]))
    assert np.isnan(result["point"])


def test_shrink_moves_small_samples_to_prior() -> None:
    estimate = pd.Series([0.5, 0.5])
    size = pd.Series([0.0, 10_000.0])
    result = shrink_toward(estimate, size, prior=0.1, k=10.0)
    assert result.iloc[0] == pytest.approx(0.1)  # n=0 -> prior puro
    assert result.iloc[1] == pytest.approx(0.5, abs=1e-3)  # n grande -> dado local


def test_shrink_with_zero_k_keeps_estimate() -> None:
    result = shrink_toward(pd.Series([0.3]), pd.Series([1.0]), prior=0.0, k=0.0)
    assert result.iloc[0] == pytest.approx(0.3)


def test_entropy_weights_sum_to_one() -> None:
    matrix = pd.DataFrame({"a": [1, 2, 3, 4], "b": [10, 10, 10, 10], "c": [1, 100, 2, 3]})
    weights = entropy_weights(matrix)
    assert weights.sum() == pytest.approx(1.0)
    assert (weights >= 0).all()
    # A coluna constante não carrega informação -> peso mínimo.
    assert weights[1] == pytest.approx(0.0, abs=1e-6)


def test_kruskal_returns_valid_pvalue() -> None:
    result = kruskal_h(
        {
            "a": pd.Series([1.0, 2.0, 3.0, 4.0]),
            "b": pd.Series([10.0, 11.0, 12.0, 13.0]),
        }
    )
    assert 0.0 <= result["pvalue"] <= 1.0
    assert result["groups"] == 2


def test_kruskal_needs_two_groups() -> None:
    result = kruskal_h({"a": pd.Series([1.0, 2.0])})
    assert np.isnan(result["pvalue"])


def test_benjamini_hochberg_matches_hand_example() -> None:
    raw = pd.Series([0.001, 0.008, 0.039, 0.041, 0.042])
    adjusted = benjamini_hochberg(raw)
    expected = [0.005, 0.020, 0.042, 0.042, 0.042]
    assert adjusted.tolist() == pytest.approx(expected)


def test_benjamini_hochberg_is_monotone_and_bounded() -> None:
    raw = pd.Series([0.9, 0.01, 0.5, 0.03])
    adjusted = benjamini_hochberg(raw)
    assert (adjusted >= raw).all()
    assert (adjusted <= 1.0).all()
    order = raw.sort_values().index
    assert adjusted.loc[order].is_monotonic_increasing


def test_benjamini_hochberg_preserves_nan() -> None:
    raw = pd.Series([0.01, np.nan, 0.04])
    adjusted = benjamini_hochberg(raw)
    assert np.isnan(adjusted.iloc[1])
    assert np.isfinite(adjusted.iloc[0])
    assert np.isfinite(adjusted.iloc[2])


def test_bootstrap_test_detects_clear_difference() -> None:
    previous = np.array([100.0] * 12)
    current = previous * 1.10
    p_value = bootstrap_ratio_test(current, previous, null_value=0.0, n_boot=500, seed=1)
    assert p_value < 0.01


def test_bootstrap_test_is_high_when_observed_equals_null() -> None:
    previous = np.array([100.0, 120.0, 90.0, 110.0, 105.0, 95.0, 100.0, 130.0])
    p_value = bootstrap_ratio_test(previous, previous, null_value=0.0, n_boot=500, seed=1)
    assert p_value > 0.99


def test_bootstrap_test_handles_empty_input() -> None:
    p_value = bootstrap_ratio_test(np.array([]), np.array([]), null_value=0.0)
    assert np.isnan(p_value)
