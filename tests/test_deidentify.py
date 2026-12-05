"""Anonimização: IDs, preservação do YoY e evidência de utilidade."""

from __future__ import annotations

import re

import pandas as pd
import pytest

from retail_growth.deidentify import (
    DEFAULT_SEED,
    deidentify,
    pseudonymize_stores,
    utility_report,
)


def test_pseudonyms_follow_state_pattern(raw_frame: pd.DataFrame) -> None:
    ids = pseudonymize_stores(raw_frame)
    assert ids.str.match(r"^[A-Z]{2}\d{3}$").all()
    assert ids.nunique() == len(raw_frame)


def test_pseudonyms_keep_state_and_are_deterministic(raw_frame: pd.DataFrame) -> None:
    first = pseudonymize_stores(raw_frame)
    second = pseudonymize_stores(raw_frame)
    assert first.equals(second)
    for original, pseudonym in zip(raw_frame["state"], first, strict=True):
        assert pseudonym.startswith(f"{original}")


def test_pseudonyms_do_not_leak_legacy_codes() -> None:
    """Códigos no padrão antigo (3 letras) não podem sobreviver à anonimização."""
    legacy = pd.DataFrame({"store_id": ["ACS", "AJP", "ALC"], "state": ["DF", "SE", "RJ"]})
    ids = pseudonymize_stores(legacy)
    assert set(ids).isdisjoint({"ACS", "AJP", "ALC"})
    assert ids.nunique() == 3


def test_deidentify_preserves_yoy(raw_frame: pd.DataFrame) -> None:
    result = deidentify(raw_frame)
    original = raw_frame["net_sales_current"] / raw_frame["net_sales_previous"] - 1
    masked = result.frame["net_sales_current"] / result.frame["net_sales_previous"] - 1
    assert (original - masked).abs().max() < 1e-4


def test_deidentify_preserves_counts_as_integers(raw_frame: pd.DataFrame) -> None:
    result = deidentify(raw_frame)
    assert result.frame["footfall_current"].dtype.kind == "i"
    assert result.frame["transactions_current"].dtype.kind == "i"


def test_deidentify_is_reproducible_with_same_seed(raw_frame: pd.DataFrame) -> None:
    first = deidentify(raw_frame, seed=DEFAULT_SEED)
    second = deidentify(raw_frame, seed=DEFAULT_SEED)
    pd.testing.assert_frame_equal(first.frame, second.frame)


def test_deidentify_changes_with_different_seed(raw_frame: pd.DataFrame) -> None:
    first = deidentify(raw_frame, seed=1)
    second = deidentify(raw_frame, seed=2)
    assert not first.frame["net_sales_current"].equals(second.frame["net_sales_current"])


def test_utility_report_keeps_rank_structure(raw_frame: pd.DataFrame) -> None:
    result = deidentify(raw_frame)
    assert result.utility["spearman_sales"] > 0.99
    assert result.utility["max_abs_yoy_diff"] < 1e-4
    assert result.utility["top_overlap"] > 0.8


def test_utility_report_rejects_mismatched_lengths(raw_frame: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="mesmo número de linhas"):
        utility_report(raw_frame, raw_frame.iloc[:-1])


def test_deidentify_metadata_documents_the_method(raw_frame: pd.DataFrame) -> None:
    metadata = deidentify(raw_frame).metadata
    assert metadata["rows"] == len(raw_frame)
    assert metadata["seed"] == DEFAULT_SEED
    assert "pseudonym" in metadata["method"]


def test_output_has_no_regex_of_original_brand(raw_frame: pd.DataFrame) -> None:
    """O CSV publicado não deve conter termos que identifiquem a origem."""
    result = deidentify(raw_frame)
    text = result.frame.to_csv(index=False).upper()
    assert not re.search(r"C\s*&\s*A|CEA", text)
