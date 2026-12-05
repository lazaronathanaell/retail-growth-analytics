"""Borda do sistema: leitura, renomeação e serialização."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from retail_growth.io import (
    DataSourceError,
    frame_to_records,
    load_dataset,
    resolve_input,
    write_json,
)
from retail_growth.schema import SchemaError

LEGACY_HEADERS = {
    "Cod_Loja": "SP-001",
    "SV_CEA": 100.0,
    "REGIAO": "Sudeste",
    "UF": "SP",
    "Sale $ Act": 1000.0,
    "Sale $ LY": 900.0,
    "Fluxo Act": 100,
    "Fluxo LY": 120,
    "Tickets Act": 10,
    "Tickets LY": 12,
}


def test_loads_csv_with_legacy_headers(tmp_path: Path) -> None:
    path = tmp_path / "legacy.csv"
    pd.DataFrame([LEGACY_HEADERS]).to_csv(path, index=False)
    loaded = load_dataset(path)
    assert "net_sales_current" in loaded.frame.columns
    assert loaded.column_map["Sale $ Act"] == "net_sales_current"
    assert loaded.frame["state"].iloc[0] == "SP"
    assert loaded.raw_rows == 1


def test_loads_excel_and_selects_sheet(tmp_path: Path) -> None:
    path = tmp_path / "book.xlsx"
    with pd.ExcelWriter(path) as writer:
        pd.DataFrame([LEGACY_HEADERS]).to_excel(writer, sheet_name="dados", index=False)
        pd.DataFrame({"x": [1]}).to_excel(writer, sheet_name="outra", index=False)
    loaded = load_dataset(path)
    assert loaded.sheet == "dados"

    with pytest.raises(DataSourceError, match="não existe"):
        load_dataset(path, sheet="inexistente")


def test_unsupported_suffix_raises(tmp_path: Path) -> None:
    path = tmp_path / "data.txt"
    path.write_text("nada")
    with pytest.raises(DataSourceError, match="Formato não suportado"):
        load_dataset(path)


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(DataSourceError, match="não encontrado"):
        load_dataset(tmp_path / "nada.csv")


def test_missing_columns_raise_schema_error(tmp_path: Path) -> None:
    path = tmp_path / "incomplete.csv"
    pd.DataFrame([{"Cod_Loja": "A", "UF": "SP"}]).to_csv(path, index=False)
    with pytest.raises(SchemaError):
        load_dataset(path)


def test_resolve_input_prefers_explicit_path(tmp_path: Path) -> None:
    path = tmp_path / "explicit.csv"
    path.write_text("store_id\n")
    assert resolve_input(path) == path


def test_resolve_input_rejects_missing_explicit_path(tmp_path: Path) -> None:
    with pytest.raises(DataSourceError, match="não encontrado"):
        resolve_input(tmp_path / "missing.csv")


def test_frame_to_records_converts_nan_to_none() -> None:
    frame = pd.DataFrame({"a": [1.0, np.nan], "b": ["x", "y"]})
    records = frame_to_records(frame)
    assert records[0]["a"] == 1.0
    assert records[1]["a"] is None


def test_write_json_sanitizes_non_finite(tmp_path: Path) -> None:
    path = tmp_path / "payload.json"
    write_json(path, {"value": float("nan"), "nested": [float("inf")]})
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload == {"value": None, "nested": [None]}
