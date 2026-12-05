"""Fixtures compartilhadas: um dataset sintético pequeno, com números conferíveis."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from retail_growth.config import load_config
from retail_growth.io import LoadedDataset
from retail_growth.metrics import compute_store_metrics
from retail_growth.pipeline import Analysis, run_analysis
from retail_growth.segmentation import build_store_table

CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "analysis.toml"

#: Base desenhada à mão para que as contas possam ser verificadas na mão.
ROWS: list[dict[str, object]] = [
    # UF/região, área, vendas Act/LY, fluxo Act/LY, tickets Act/LY
    {
        "store_id": "SP-001",
        "state": "SP",
        "region": "Sudeste",
        "area_m2": 100.0,
        "net_sales_current": 1000.0,
        "net_sales_previous": 900.0,
        "footfall_current": 100,
        "footfall_previous": 120,
        "transactions_current": 10,
        "transactions_previous": 12,
    },
    {
        "store_id": "SP-002",
        "state": "SP",
        "region": "Sudeste",
        "area_m2": 200.0,
        "net_sales_current": 2000.0,
        "net_sales_previous": 2000.0,
        "footfall_current": 200,
        "footfall_previous": 180,
        "transactions_current": 20,
        "transactions_previous": 20,
    },
    {
        "store_id": "SP-003",
        "state": "SP",
        "region": "Sudeste",
        "area_m2": -1.0,
        "net_sales_current": 500.0,
        "net_sales_previous": 400.0,
        "footfall_current": 50,
        "footfall_previous": 50,
        "transactions_current": 5,
        "transactions_previous": 5,
    },
    {
        "store_id": "RJ-001",
        "state": "RJ",
        "region": "Sudeste",
        "area_m2": 150.0,
        "net_sales_current": 1500.0,
        "net_sales_previous": 1600.0,
        "footfall_current": 150,
        "footfall_previous": 140,
        "transactions_current": 18,
        "transactions_previous": 16,
    },
    {
        "store_id": "RJ-002",
        "state": "RJ",
        "region": "Sudeste",
        "area_m2": 120.0,
        "net_sales_current": 900.0,
        "net_sales_previous": 1000.0,
        "footfall_current": 90,
        "footfall_previous": 100,
        "transactions_current": 9,
        "transactions_previous": 10,
    },
    {
        "store_id": "BA-001",
        "state": "BA",
        "region": "Nordeste",
        "area_m2": 180.0,
        "net_sales_current": 1800.0,
        "net_sales_previous": 1700.0,
        "footfall_current": 180,
        "footfall_previous": 170,
        "transactions_current": 15,
        "transactions_previous": 14,
    },
    {
        "store_id": "BA-002",
        "state": "BA",
        "region": "Nordeste",
        "area_m2": 220.0,
        "net_sales_current": 2200.0,
        "net_sales_previous": 2300.0,
        "footfall_current": 200,
        "footfall_previous": 210,
        "transactions_current": 22,
        "transactions_previous": 22,
    },
    {
        "store_id": "PE-001",
        "state": "PE",
        "region": "Nordeste",
        "area_m2": 90.0,
        "net_sales_current": 700.0,
        "net_sales_previous": 650.0,
        "footfall_current": 80,
        "footfall_previous": 70,
        "transactions_current": 7,
        "transactions_previous": 6,
    },
    {
        "store_id": "PE-002",
        "state": "PE",
        "region": "Nordeste",
        "area_m2": 300.0,
        "net_sales_current": 4000.0,
        "net_sales_previous": 3900.0,
        "footfall_current": 400,
        "footfall_previous": 380,
        "transactions_current": 40,
        "transactions_previous": 39,
    },
]


def make_frame(rows: list[dict[str, object]] | None = None) -> pd.DataFrame:
    """Constrói o DataFrame canônico a partir das linhas do fixture."""
    return pd.DataFrame(ROWS if rows is None else rows)


@pytest.fixture(scope="session")
def config():
    return load_config(CONFIG_PATH)


@pytest.fixture(scope="session")
def raw_frame() -> pd.DataFrame:
    return make_frame()


@pytest.fixture(scope="session")
def loaded(raw_frame: pd.DataFrame) -> LoadedDataset:
    return LoadedDataset(
        frame=raw_frame.copy(),
        source=Path("synthetic.csv"),
        sheet=None,
        column_map={},
        raw_rows=len(raw_frame),
    )


@pytest.fixture(scope="session")
def metrics(raw_frame: pd.DataFrame, config) -> pd.DataFrame:
    return compute_store_metrics(raw_frame.copy(), min_area_m2=config.data.min_area_m2)


@pytest.fixture(scope="session")
def stores(metrics: pd.DataFrame, config) -> pd.DataFrame:
    return build_store_table(metrics.copy(), config)


@pytest.fixture(scope="session")
def analysis(loaded: LoadedDataset, config) -> Analysis:
    return run_analysis(loaded, config)


@pytest.fixture(scope="session")
def potential(analysis: Analysis):
    return analysis.potential
