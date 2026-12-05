"""Métricas: convenções de divisão, YoY e a identidade da decomposição."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from retail_growth.metrics import (
    CONTRIBUTION_COLUMNS,
    compute_store_metrics,
    log_ratio,
    pct_change,
    safe_divide,
)


def test_safe_divide_returns_nan_on_zero_denominator() -> None:
    result = safe_divide(pd.Series([10.0, 20.0]), pd.Series([0.0, 5.0]))
    assert np.isnan(result.iloc[0])
    assert result.iloc[1] == pytest.approx(4.0)


def test_safe_divide_propagates_nan() -> None:
    result = safe_divide(pd.Series([10.0]), pd.Series([np.nan]))
    assert np.isnan(result.iloc[0])


def test_pct_change() -> None:
    result = pct_change(pd.Series([110.0]), pd.Series([100.0]))
    assert result.iloc[0] == pytest.approx(0.10)


def test_log_ratio_handles_zero_without_infinity() -> None:
    result = log_ratio(pd.Series([0.0]), pd.Series([100.0]))
    assert np.isfinite(result.iloc[0])
    assert result.iloc[0] < -20  # ln(1e-9 / 100)


def test_conversion_and_ticket_are_recomputed_correctly(metrics: pd.DataFrame) -> None:
    row = metrics.set_index("store_id").loc["SP-001"]
    assert row["conversion_current"] == pytest.approx(10 / 100)
    assert row["avg_ticket_current"] == pytest.approx(1000 / 10)
    assert row["sales_per_m2_current"] == pytest.approx(1000 / 100)


def test_decomposition_sums_to_sales_change(metrics: pd.DataFrame) -> None:
    contributions = metrics[list(CONTRIBUTION_COLUMNS)].sum(axis=1)
    residual = (metrics["contrib_total"] - contributions).abs()
    assert residual.max() < 1e-9


def test_decomposition_residual_is_zero(metrics: pd.DataFrame) -> None:
    assert metrics["contrib_residual"].abs().max() < 1e-9


def test_invalid_area_yields_nan_productivity_but_keeps_row(metrics: pd.DataFrame) -> None:
    row = metrics.set_index("store_id").loc["SP-003"]
    assert bool(row["area_valid"]) is False
    assert pd.isna(row["sales_per_m2_current"])
    assert row["net_sales_yoy"] == pytest.approx(500 / 400 - 1)


def test_metrics_do_not_drop_rows(raw_frame: pd.DataFrame) -> None:
    assert len(compute_store_metrics(raw_frame, min_area_m2=1.0)) == len(raw_frame)


def test_previous_denominator_zero_is_nan() -> None:
    frame = pd.DataFrame(
        {
            "store_id": ["X"],
            "state": ["SP"],
            "region": ["Sudeste"],
            "area_m2": [100.0],
            "net_sales_current": [100.0],
            "net_sales_previous": [0.0],
            "footfall_current": [10],
            "footfall_previous": [10],
            "transactions_current": [1],
            "transactions_previous": [1],
        }
    )
    result = compute_store_metrics(frame)
    assert np.isnan(result["net_sales_yoy"].iloc[0])
