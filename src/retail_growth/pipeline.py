"""Orquestração: uma base entra, um objeto de análise completo sai.

O :class:`Analysis` é a fronteira entre "calcular" e "apresentar". Qualquer
saída (Excel, HTML, PPTX, Markdown) consome o mesmo objeto — logo, todas as
mídias nunca discordam entre si.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from retail_growth.aggregate import summarize, totals
from retail_growth.config import AnalysisConfig
from retail_growth.io import LoadedDataset, load_dataset
from retail_growth.metrics import compute_store_metrics
from retail_growth.potential import PotentialResult, build_potential
from retail_growth.quality import QualityReport, build_quality_report
from retail_growth.segmentation import add_level_benchmarks, build_store_table, driver_summary


@dataclass
class Analysis:
    """Resultado completo de uma execução do pipeline."""

    loaded: LoadedDataset
    stores: pd.DataFrame
    by_state: pd.DataFrame
    by_region: pd.DataFrame
    totals: dict[str, float]
    quality: QualityReport
    potential: PotentialResult
    drivers: pd.DataFrame
    config: AnalysisConfig


def _with_region(state_table: pd.DataFrame, stores: pd.DataFrame) -> pd.DataFrame:
    """Anexa a região de cada UF — útil para recortes e para o relatório."""
    region_by_state = stores.groupby("state", dropna=False)["region"].first().rename("region").reset_index()
    columns = list(state_table.columns)
    merged = state_table.merge(region_by_state, on="state", how="left")
    ordered = columns[:1] + ["region"] + [c for c in columns[1:] if c in merged.columns]
    return merged.loc[:, [c for c in ordered if c in merged.columns]]


def run_analysis(loaded: LoadedDataset, config: AnalysisConfig) -> Analysis:
    """Executa o pipeline analítico sobre uma base já carregada."""
    metrics = compute_store_metrics(loaded.frame, min_area_m2=config.data.min_area_m2)
    stores = build_store_table(metrics, config)

    quality = build_quality_report(loaded.frame, stores, min_area_m2=config.data.min_area_m2)
    potential = build_potential(stores, config)

    threshold = config.productivity.threshold_pct
    return Analysis(
        loaded=loaded,
        stores=stores,
        by_state=add_level_benchmarks(_with_region(summarize(stores, "state"), stores), threshold),
        by_region=add_level_benchmarks(summarize(stores, "region"), threshold),
        totals=totals(stores),
        quality=quality,
        potential=potential,
        drivers=driver_summary(stores),
        config=config,
    )


def run_from_path(
    path: Path | str,
    config: AnalysisConfig,
    *,
    sheet: str | None = None,
) -> Analysis:
    """Atalho: carrega o arquivo e executa a análise."""
    return run_analysis(load_dataset(path, sheet=sheet), config)
