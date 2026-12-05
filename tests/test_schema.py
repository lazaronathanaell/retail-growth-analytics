"""Contrato de dados: normalização de cabeçalho, aliases e validação."""

from __future__ import annotations

import pandas as pd
import pytest

from retail_growth.schema import (
    REQUIRED_COLUMNS,
    SchemaError,
    normalize_columns,
    normalize_header,
    validate_schema,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Sale $ Act", "sale_act"),
        (" SV_CEA ", "sv_cea"),
        ("Cod_Loja", "cod_loja"),
        ("Fluxo  LY", "fluxo_ly"),
        ("Tickets Act", "tickets_act"),
    ],
)
def test_normalize_header(raw: str, expected: str) -> None:
    assert normalize_header(raw) == expected


def test_normalize_columns_maps_legacy_headers() -> None:
    frame = pd.DataFrame(
        columns=[
            "Cod_Loja",
            "SV_CEA",
            "REGIAO",
            "UF",
            "Sale $ Act",
            "Sale $ LY",
            "Fluxo Act",
            "Fluxo LY",
            "Tickets Act",
            "Tickets LY",
        ]
    )
    normalized, column_map = normalize_columns(frame)
    assert set(normalized.columns) == set(REQUIRED_COLUMNS)
    assert column_map["Sale $ Act"] == "net_sales_current"
    assert column_map["SV_CEA"] == "area_m2"
    assert column_map["UF"] == "state"


def test_normalize_columns_rejects_ambiguous_duplicates() -> None:
    frame = pd.DataFrame(columns=["net_sales_current", "Sale $ Act"])
    frame.loc[0] = [1, 2]
    with pytest.raises(SchemaError, match="duplicadas"):
        normalize_columns(frame)


def test_validate_schema_lists_every_missing_column() -> None:
    frame = pd.DataFrame({"store_id": ["A"], "state": ["SP"]})
    with pytest.raises(SchemaError) as error:
        validate_schema(frame)
    message = str(error.value)
    assert "net_sales_current" in message
    assert "footfall_previous" in message


def test_validate_schema_accepts_complete_frame(raw_frame: pd.DataFrame) -> None:
    validate_schema(raw_frame)  # não levanta
