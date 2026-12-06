"""Triangulação: coerência interna das três lentes e do índice."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from retail_growth.labels import QUADRANTS, RATING_LABELS
from retail_growth.potential import build_potential


def test_benchmarks_are_ordered(potential) -> None:
    benchmarks = potential.benchmarks
    assert benchmarks["base_value"] <= benchmarks["target_value"]
    assert benchmarks["n_stores"] > 0


def test_headroom_low_is_not_above_high(potential) -> None:
    states = potential.by_state
    assert (states["headroom_brl_low"] <= states["headroom_brl_high"] + 1e-6).all()
    assert (states["headroom_pct_low"] <= states["headroom_pct_high"] + 1e-9).all()


def test_scores_are_within_zero_and_hundred(potential) -> None:
    for column in ("momentum_score", "headroom_score", "risk_score", "gpi"):
        values = potential.by_state[column].dropna()
        assert values.between(0, 100).all(), column


def test_ranks_are_a_permutation(potential) -> None:
    states = potential.by_state
    ranks = sorted(states["gpi_rank"].dropna().tolist())
    assert ranks == list(range(1, len(states) + 1))


def test_gpi_is_consistent_with_weights(potential, analysis) -> None:
    config = analysis.config.potential
    states = analysis.potential.by_state
    expected = (
        config.weight_momentum * states["momentum_score"]
        + config.weight_headroom * states["headroom_score"]
        + config.weight_risk * (100 - states["risk_score"])
    )
    assert np.allclose(expected, states["gpi"])


def test_quadrant_matches_scores(potential) -> None:
    for _, row in potential.by_state.iterrows():
        expected_high_momentum = row["momentum_score"] >= 50
        expected_high_headroom = row["headroom_score"] >= 50
        expected = {
            (True, True): "accelerate",
            (False, True): "recover",
            (True, False): "sustain",
            (False, False): "restructure",
        }[(expected_high_momentum, expected_high_headroom)]
        assert row["quadrant"] == expected
        assert row["quadrant_label"] == QUADRANTS[expected]["label"]


def test_ratings_are_from_the_vocabulary(potential) -> None:
    for column in ("momentum_rating", "headroom_rating", "risk_rating"):
        assert set(potential.by_state[column]).issubset(set(RATING_LABELS.values()))


def test_triangulation_labels_are_known(potential) -> None:
    labels = potential.by_state["triangulation"].unique()
    for label in labels:
        assert label.startswith(("Consistente", "Convergente", "Divergente"))


def test_sensitivity_baseline_matches_gpi_rank(potential) -> None:
    merged = potential.sensitivity.merge(potential.by_state[["state", "gpi_rank"]], on="state", how="left")
    assert (merged["rank_baseline"] == merged["gpi_rank"]).all()


def test_sensitivity_ranks_are_in_range(potential) -> None:
    count = len(potential.by_state)
    ranks = potential.sensitivity[[c for c in potential.sensitivity if c.startswith("rank_")]]
    assert ranks.min().min() >= 1
    assert ranks.max().max() <= count


def test_top_window_share_is_a_probability(potential) -> None:
    share = potential.sensitivity["top_window_share"].dropna()
    assert share.between(0, 1).all()


def test_region_potential_equals_sum_of_states(potential) -> None:
    state_total = potential.by_state["headroom_brl_high"].sum()
    region_total = potential.by_region["potential_brl_high"].sum()
    assert region_total == pytest.approx(state_total)


def test_statistical_tests_have_valid_pvalues(potential) -> None:
    for name in ("yoy_by_region", "productivity_by_region"):
        pvalue = potential.tests[name]["pvalue"]
        assert 0.0 <= pvalue <= 1.0


def test_fdr_columns_are_consistent(potential) -> None:
    states = potential.by_state
    assert {"p_value", "p_adjusted", "differs_from_network"} <= set(states.columns)
    tested = states.dropna(subset=["p_adjusted"])
    assert (tested["p_adjusted"] >= tested["p_value"] - 1e-9).all()
    assert tested["p_adjusted"].between(0, 1).all()
    expected = tested["p_adjusted"] < 0.05
    assert (tested["differs_from_network"] == expected).all()


def test_small_states_are_not_tested(potential) -> None:
    # O fixture tem menos de 5 lojas por UF: nenhuma deve ser testada.
    states = potential.by_state
    assert states["p_adjusted"].isna().all()
    assert not states["differs_from_network"].any()


def test_bootstrap_rank_interval_is_ordered(potential) -> None:
    states = potential.by_state
    assert (states["rank_boot_p10"] <= states["rank_boot_median"] + 1e-9).all()
    assert (states["rank_boot_median"] <= states["rank_boot_p90"] + 1e-9).all()
    count = len(states)
    assert states["rank_boot_p10"].min() >= 1
    assert states["rank_boot_p90"].max() <= count


def test_bootstrap_top_share_is_a_probability(potential) -> None:
    share = potential.by_state["top_share_boot"].dropna()
    assert share.between(0, 1).all()


def test_top_set_overlap_is_a_fraction(potential) -> None:
    assert 0.0 <= potential.top_set_overlap <= 1.0


def test_potential_is_reproducible(analysis, config) -> None:
    """Mesma entrada + mesma seed -> mesmo ranking (sem aleatoriedade solta)."""

    first = build_potential(analysis.stores.copy(), config).by_state
    second = build_potential(analysis.stores.copy(), config).by_state
    pd.testing.assert_frame_equal(first, second)
