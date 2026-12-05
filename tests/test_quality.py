"""Qualidade de dados: cada verificação precisa acusar o problema certo."""

from __future__ import annotations

import pandas as pd

from retail_growth.metrics import compute_store_metrics
from retail_growth.quality import (
    SEVERITY_ERROR,
    SEVERITY_OK,
    SEVERITY_WARN,
    build_quality_report,
)


def _report(frame: pd.DataFrame, *, min_area_m2: float = 1.0):
    metrics = compute_store_metrics(frame, min_area_m2=min_area_m2)
    return build_quality_report(frame, metrics, min_area_m2=min_area_m2)


def test_clean_frame_has_no_errors(raw_frame: pd.DataFrame) -> None:
    report = _report(raw_frame)
    assert report.status != SEVERITY_ERROR
    assert report.is_ready is True


def test_invalid_area_is_flagged(raw_frame: pd.DataFrame) -> None:
    report = _report(raw_frame)
    check = next(c for c in report.checks if c.code == "invalid_area")
    assert check.count == 1
    assert check.severity == SEVERITY_WARN


def test_duplicate_store_is_an_error(raw_frame: pd.DataFrame) -> None:
    duplicated = pd.concat([raw_frame, raw_frame.iloc[[0]]], ignore_index=True)
    report = _report(duplicated)
    check = next(c for c in report.checks if c.code == "duplicate_store_id")
    assert check.severity == SEVERITY_ERROR
    assert check.count >= 2
    assert report.is_ready is False


def test_transactions_above_footfall_is_an_error(raw_frame: pd.DataFrame) -> None:
    broken = raw_frame.copy()
    broken.loc[0, "transactions_current"] = broken.loc[0, "footfall_current"] + 1
    report = _report(broken)
    check = next(c for c in report.checks if c.code == "transactions_above_footfall")
    assert check.severity == SEVERITY_ERROR


def test_negative_measure_is_an_error(raw_frame: pd.DataFrame) -> None:
    broken = raw_frame.copy()
    broken.loc[0, "net_sales_current"] = -10.0
    report = _report(broken)
    check = next(c for c in report.checks if c.code == "negative_measures")
    assert check.severity == SEVERITY_ERROR


def test_decomposition_closes(raw_frame: pd.DataFrame) -> None:
    report = _report(raw_frame)
    check = next(c for c in report.checks if c.code == "decomposition_residual")
    assert check.severity == SEVERITY_OK


def test_zero_denominator_is_flagged(raw_frame: pd.DataFrame) -> None:
    broken = raw_frame.copy()
    broken.loc[0, "net_sales_previous"] = 0.0
    report = _report(broken)
    check = next(c for c in report.checks if c.code == "zero_denominators")
    assert check.count == 1
    assert check.severity == SEVERITY_WARN


def test_state_coverage_detects_missing_states(raw_frame: pd.DataFrame) -> None:
    report = _report(raw_frame)
    check = next(c for c in report.checks if c.code == "state_coverage")
    assert check.severity == SEVERITY_WARN
    assert "UFs ausentes" in check.detail


def test_report_frame_has_expected_columns(analysis) -> None:
    frame = analysis.quality.to_frame()
    assert list(frame.columns) == ["code", "check", "severity", "count", "detail"]
    assert len(frame) >= 8


def test_summary_contains_status(analysis) -> None:
    summary = analysis.quality.summary()
    assert summary["status"] in {SEVERITY_OK, SEVERITY_WARN, SEVERITY_ERROR}
    assert summary["stores"] == 9
