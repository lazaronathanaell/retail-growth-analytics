"""Formatação pt-BR — a mesma usada em Markdown, HTML e PPTX."""

from __future__ import annotations

import numpy as np

from retail_growth.reporting.format import brl, compact_brl, integer, number, pct, score, truncate


def test_number_uses_brazilian_separators() -> None:
    assert number(1234.567, decimals=2) == "1.234,57"
    assert number(1234) == "1.234"


def test_number_suppresses_negative_zero() -> None:
    assert number(-0.0001) == "0"
    assert number(-0.004, decimals=1) == "0,0"


def test_number_handles_missing_values() -> None:
    assert number(None) == "-"
    assert number(np.nan) == "-"
    assert number(float("inf")) == "-"


def test_integer() -> None:
    assert integer(1_234_567) == "1.234.567"


def test_brl() -> None:
    assert brl(1234) == "R$ 1.234"
    assert brl(-1234) == "R$ -1.234"


def test_compact_brl_units() -> None:
    assert compact_brl(8_700_000_000) == "R$ 8,7 bi"
    assert compact_brl(-2_500_000) == "-R$ 2,5 mi"
    assert compact_brl(12_300) == "R$ 12,3 mil"
    assert compact_brl(900) == "R$ 900"


def test_pct_signed_by_default() -> None:
    assert pct(0.1234) == "+12,3%"
    assert pct(-0.004) == "-0,4%"


def test_pct_unsigned_for_shares() -> None:
    assert pct(0.5, signed=False) == "50,0%"
    assert pct(-0.5, signed=False) == "-50,0%"


def test_pct_negative_zero() -> None:
    assert pct(-0.00001) == "0,0%"


def test_score() -> None:
    assert score(79.36) == "79,4"


def test_truncate_keeps_whole_words() -> None:
    assert truncate("palavra outra coisa", 12).endswith("…")
    assert len(truncate("curto", 20)) == 5
