"""Segmentação: driver dominante, benchmarks e priorização."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from retail_growth.segmentation import (
    FLAG_MISSING,
    FLAG_NEUTRAL,
    FLAG_SUB,
    FLAG_SUPER,
    add_level_benchmarks,
    add_primary_driver,
    add_priority_score,
    add_productivity_flags,
    flag_from_gap,
)


def _store(
    sales: float, sales_ly: float, footfall: float, footfall_ly: float, tickets: float, tickets_ly: float
) -> pd.DataFrame:
    frame = pd.DataFrame(
        {
            "store_id": ["X"],
            "state": ["SP"],
            "region": ["Sudeste"],
            "area_m2": [100.0],
            "net_sales_current": [sales],
            "net_sales_previous": [sales_ly],
            "footfall_current": [footfall],
            "footfall_previous": [footfall_ly],
            "transactions_current": [tickets],
            "transactions_previous": [tickets_ly],
        }
    )
    from retail_growth.metrics import compute_store_metrics

    return compute_store_metrics(frame)


def test_growth_store_is_classified_as_growth() -> None:
    result = add_primary_driver(_store(1100, 1000, 100, 100, 10, 10))
    assert result["primary_driver"].iloc[0] == "growth"


def test_footfall_driven_decline() -> None:
    # vendas e fluxo caem 10%; conversão e ticket ficam iguais.
    result = add_primary_driver(_store(900, 1000, 90, 100, 9, 10))
    row = result.iloc[0]
    assert row["primary_driver"] == "footfall"
    assert row["primary_driver_share"] == pytest.approx(1.0, abs=1e-6)
    assert row["driver_label"] == "Fluxo"


def test_conversion_driven_decline() -> None:
    # fluxo constante, vendas caem 10% -> conversão cai ~20%, ticket sobe ~12,5%.
    result = add_primary_driver(_store(900, 1000, 100, 100, 8, 10))
    assert result["primary_driver"].iloc[0] == "conversion"


def test_ticket_driven_decline() -> None:
    # fluxo e tickets constantes, vendas caem 10% -> só o ticket se move.
    result = add_primary_driver(_store(900, 1000, 100, 100, 10, 10))
    assert result["primary_driver"].iloc[0] == "avg_ticket"


def test_driver_share_between_zero_and_one(stores: pd.DataFrame) -> None:
    declining = stores.loc[stores["net_sales_yoy"] < 0]
    share = declining["primary_driver_share"].dropna()
    assert not share.empty
    assert ((share >= 0) & (share <= 1)).all()


@pytest.mark.parametrize(
    ("gap", "expected"),
    [
        (0.20, FLAG_SUPER),
        (0.199, FLAG_NEUTRAL),
        (-0.20, FLAG_SUB),
        (-0.199, FLAG_NEUTRAL),
        (np.nan, FLAG_MISSING),
    ],
)
def test_flag_boundaries_are_inclusive(gap: float, expected: str) -> None:
    result = flag_from_gap(pd.Series([gap]), threshold_pct=0.20)
    assert result.iloc[0] == expected


def test_productivity_flags_use_state_median(stores: pd.DataFrame) -> None:
    flagged = add_productivity_flags(stores, threshold_pct=0.20)
    state_median = stores.loc[stores["state"] == "SP", "sales_per_m2_current"].median()
    sp_row = flagged.set_index("store_id").loc["SP-001"]
    assert sp_row["benchmark_state"] == pytest.approx(state_median)
    assert sp_row["sales_per_m2_vs_state"] == pytest.approx(sp_row["sales_per_m2_current"] / state_median - 1)


def test_priority_score_increases_with_traffic() -> None:
    frame = pd.DataFrame(
        {
            "net_sales_delta": [-1000.0, -1000.0],
            "footfall_current": [100.0, 100_000.0],
        }
    )
    result = add_priority_score(frame, traffic_weight=0.10)
    assert result["priority_score"].iloc[1] > result["priority_score"].iloc[0]


def test_priority_score_ignores_growth() -> None:
    frame = pd.DataFrame({"net_sales_delta": [500.0], "footfall_current": [10.0]})
    result = add_priority_score(frame, traffic_weight=0.10)
    assert result["priority_score"].iloc[0] == 0.0


def test_level_benchmark_compares_against_network_median(stores: pd.DataFrame) -> None:
    by_state = (
        stores.groupby("state").agg(sales_per_m2_current=("sales_per_m2_current", "median")).reset_index()
    )
    result = add_level_benchmarks(by_state, threshold_pct=0.20)
    median = by_state["sales_per_m2_current"].median()
    assert result["benchmark_national"].iloc[0] == pytest.approx(median)
    assert result["sales_per_m2_vs_national"].iloc[0] == pytest.approx(
        by_state["sales_per_m2_current"].iloc[0] / median - 1
    )
