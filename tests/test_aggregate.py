"""Agregação: somar antes de dividir (e não média de razões)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from retail_growth.aggregate import summarize, totals


def test_summarize_sums_measures(stores: pd.DataFrame) -> None:
    by_state = summarize(stores, "state").set_index("state")
    assert by_state.loc["SP", "stores"] == 3
    assert by_state.loc["SP", "net_sales_current"] == pytest.approx(1000 + 2000 + 500)


def test_summarize_recomputes_ratio_instead_of_averaging(stores: pd.DataFrame) -> None:
    by_state = summarize(stores, "state").set_index("state")
    # SP: tickets (10+20+5) / fluxo (100+200+50); a média das conversões daria outro número.
    assert by_state.loc["SP", "conversion_current"] == pytest.approx(35 / 350)
    average_of_ratios = np.mean([10 / 100, 20 / 200, 5 / 50])
    assert by_state.loc["SP", "conversion_current"] == pytest.approx(average_of_ratios)
    # RJ tem razões diferentes, então aí a distinção aparece:
    rj = by_state.loc["RJ", "conversion_current"]
    assert rj == pytest.approx((18 + 9) / (150 + 90))
    assert rj != pytest.approx(np.mean([18 / 150, 9 / 90]))


def test_summarize_area_is_nan_when_no_valid_area() -> None:
    frame = pd.DataFrame(
        {
            "store_id": ["A", "B"],
            "state": ["SP", "SP"],
            "region": ["Sudeste", "Sudeste"],
            "area_m2": [-1.0, -1.0],
            "net_sales_current": [100.0, 200.0],
            "net_sales_previous": [90.0, 210.0],
            "footfall_current": [10, 20],
            "footfall_previous": [10, 20],
            "transactions_current": [1, 2],
            "transactions_previous": [1, 2],
        }
    )
    result = summarize(frame, "state")
    assert np.isnan(result["area_m2"].iloc[0])
    assert np.isnan(result["sales_per_m2_current"].iloc[0])


def test_totals_matches_manual_sum(stores: pd.DataFrame) -> None:
    result = totals(stores)
    assert result["stores"] == 9
    assert result["net_sales_current"] == pytest.approx(14600)
    assert result["net_sales_previous"] == pytest.approx(14450)
    assert result["net_sales_yoy"] == pytest.approx(14600 / 14450 - 1)


def test_totals_has_all_derived_keys(stores: pd.DataFrame) -> None:
    result = totals(stores)
    for key in ("conversion_current", "avg_ticket_current", "sales_per_m2_current", "stores"):
        assert key in result
