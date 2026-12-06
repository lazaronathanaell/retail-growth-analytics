"""Monta o payload único consumido por todas as mídias de saída.

O HTML e o PPTX leem exatamente o mesmo JSON, então uma divergência entre
apresentação e slides é impossível por construção.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd

from retail_growth import __version__
from retail_growth.io import frame_to_records
from retail_growth.pipeline import Analysis
from retail_growth.schema import COLUMNS
from retail_growth.segmentation import SIZE_BAND_LABELS

#: Colunas da base de lojas enviadas ao relatório (payload enxuto).
STORE_COLUMNS: tuple[str, ...] = (
    "store_id",
    "state",
    "region",
    "area_m2",
    "size_band",
    "net_sales_current",
    "net_sales_previous",
    "net_sales_delta",
    "net_sales_yoy",
    "footfall_current",
    "footfall_yoy",
    "conversion_current",
    "conversion_yoy",
    "avg_ticket_current",
    "avg_ticket_yoy",
    "sales_per_m2_current",
    "sales_per_m2_vs_state",
    "sales_per_m2_vs_peer",
    "productivity_flag_vs_state",
    "productivity_flag_vs_peer",
    "peer_scope",
    "primary_driver",
    "driver_label",
    "recommended_action",
    "priority_score",
)

#: Colunas das tabelas de oportunidade/risco.
RANKING_COLUMNS: tuple[str, ...] = (
    "store_id",
    "region",
    "state",
    "net_sales_current",
    "net_sales_previous",
    "net_sales_delta",
    "net_sales_yoy",
)

#: Colunas da fila de prioridades.
PRIORITY_COLUMNS: tuple[str, ...] = (
    "store_id",
    "region",
    "state",
    "net_sales_delta",
    "net_sales_yoy",
    "footfall_current",
    "footfall_yoy",
    "conversion_current",
    "conversion_yoy",
    "avg_ticket_current",
    "avg_ticket_yoy",
    "sales_per_m2_current",
    "sales_per_m2_vs_state",
    "productivity_flag_vs_state",
    "primary_driver",
    "driver_label",
    "recommended_action",
    "priority_score",
)


def _slim(frame: pd.DataFrame, columns: tuple[str, ...]) -> pd.DataFrame:
    return frame.loc[:, [c for c in columns if c in frame.columns]].copy()


def _kpis(analysis: Analysis) -> dict[str, float]:
    keys = (
        "net_sales_current",
        "net_sales_previous",
        "net_sales_delta",
        "net_sales_yoy",
        "footfall_current",
        "footfall_yoy",
        "transactions_current",
        "transactions_yoy",
        "conversion_current",
        "conversion_previous",
        "conversion_yoy",
        "avg_ticket_current",
        "avg_ticket_previous",
        "avg_ticket_yoy",
        "sales_per_m2_current",
        "sales_per_m2_previous",
        "sales_per_m2_yoy",
    )
    return {key: float(analysis.totals[key]) for key in keys}


def _peer_bands(stores: pd.DataFrame, national_median: float) -> pd.DataFrame:
    """Efeito do porte: produtividade mediana por faixa de área."""
    valid = stores.loc[stores["area_valid"]]
    if valid.empty:
        return pd.DataFrame(columns=["size_band", "stores", "median_m2", "p25_m2", "p75_m2", "vs_national"])
    bands = (
        valid.groupby("size_band", observed=True)
        .agg(
            stores=("store_id", "count"),
            median_m2=("sales_per_m2_current", "median"),
            p25_m2=("sales_per_m2_current", lambda values: float(values.quantile(0.25))),
            p75_m2=("sales_per_m2_current", lambda values: float(values.quantile(0.75))),
        )
        .reindex(list(SIZE_BAND_LABELS))
        .reset_index()
    )
    bands["vs_national"] = bands["median_m2"] / national_median - 1.0 if national_median else float("nan")
    return bands


def _potential_payload(analysis: Analysis) -> dict[str, Any]:
    potential = analysis.potential
    states = potential.by_state
    regions = potential.by_region

    total_low = float(states["headroom_brl_low"].sum())
    total_high = float(states["headroom_brl_high"].sum())
    sales = float(analysis.totals["net_sales_current"])

    top_states = states.nsmallest(5, "gpi_rank")[["state", "gpi", "gpi_rank"]]
    priority_count = int((states["priority"] == "Alta").sum())

    sensitivity = (
        potential.by_state[
            [
                "state",
                "rank_baseline",
                "rank_equal",
                "rank_momentum_heavy",
                "rank_headroom_heavy",
                "rank_entropy",
                "rank_mc_median",
                "rank_mc_p10",
                "rank_mc_p90",
                "top_window_share",
                "rank_spread",
            ]
        ].copy()
        if "rank_baseline" in potential.by_state.columns
        else potential.sensitivity
    )

    window = potential_headline_window(analysis)
    top_window = sensitivity.nsmallest(window, "rank_baseline")
    stable = int((top_window["top_window_share"] >= 0.9).sum())
    tested = states.dropna(subset=["p_adjusted"])

    headline = {
        "potential_brl_low": total_low,
        "potential_brl_high": total_high,
        "potential_pct_low": total_low / sales if sales else float("nan"),
        "potential_pct_high": total_high / sales if sales else float("nan"),
        "priority_states": priority_count,
        "window": window,
        "stable_top_states": stable,
        "top_set_overlap": float(potential.top_set_overlap),
        "tested_states": int(len(tested)),
        "significant_states": int(tested["differs_from_network"].sum()),
        "min_p_adjusted": float(tested["p_adjusted"].min()) if len(tested) else float("nan"),
        "fdr_alpha": float(analysis.config.potential.fdr_alpha),
        "min_test_stores": int(analysis.config.potential.min_test_stores),
        "top_states": frame_to_records(top_states),
    }

    return {
        "benchmarks": dict(potential.benchmarks),
        "headline": headline,
        "states": frame_to_records(states),
        "regions": frame_to_records(regions),
        "sensitivity": frame_to_records(sensitivity),
        "tests": potential.tests,
        "region_ci": frame_to_records(potential.region_ci),
        "weights": potential.weights_used,
        "config": {
            "benchmark_base": analysis.config.potential.benchmark_base,
            "benchmark_target": analysis.config.potential.benchmark_target,
            "weight_momentum": analysis.config.potential.weight_momentum,
            "weight_headroom": analysis.config.potential.weight_headroom,
            "weight_risk": analysis.config.potential.weight_risk,
            "n_simulations": analysis.config.potential.n_simulations,
            "shrinkage_k": analysis.config.potential.shrinkage_k,
            "rank_window": analysis.config.potential.rank_window,
        },
    }


def potential_headline_window(analysis: Analysis) -> int:
    """Janela de destaque usada no headline (mesma do ranking)."""
    return max(1, min(analysis.config.potential.rank_window, len(analysis.potential.by_state)))


def build_report_data(
    analysis: Analysis,
    *,
    source_label: str | None = None,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    """Serializa a análise inteira em um dicionário JSON-safe."""
    config = analysis.config
    top_n = config.report.top_n
    states_frame = analysis.stores

    opportunities = _slim(
        states_frame.sort_values("net_sales_delta", ascending=False).head(top_n), RANKING_COLUMNS
    )
    risks = _slim(states_frame.sort_values("net_sales_delta", ascending=True).head(top_n), RANKING_COLUMNS)

    flagged = states_frame.loc[states_frame["productivity_flag_vs_state"].isin(["super", "sub"])].copy()
    super_stores = _slim(
        flagged.loc[flagged["productivity_flag_vs_state"] == "super"]
        .sort_values("sales_per_m2_vs_state", ascending=False)
        .head(config.report.chart_top_n),
        (
            "store_id",
            "region",
            "state",
            "sales_per_m2_current",
            "sales_per_m2_vs_state",
            "sales_per_m2_vs_peer",
            "net_sales_yoy",
        ),
    )
    sub_stores = _slim(
        flagged.loc[flagged["productivity_flag_vs_state"] == "sub"]
        .sort_values("sales_per_m2_vs_state", ascending=True)
        .head(config.report.chart_top_n),
        (
            "store_id",
            "region",
            "state",
            "sales_per_m2_current",
            "sales_per_m2_vs_state",
            "sales_per_m2_vs_peer",
            "net_sales_yoy",
        ),
    )

    priorities = _slim(
        states_frame.sort_values("priority_score", ascending=False).head(config.priority.top_n),
        PRIORITY_COLUMNS,
    )

    national_median = float(analysis.potential.benchmarks.get("population_value") or float("nan"))
    peer_bands = _peer_bands(states_frame, national_median)

    generated = generated_at or datetime.now()
    dataset_label = source_label or analysis.loaded.source.as_posix()

    return {
        "meta": {
            "project": "Retail Growth Analytics",
            "subtitle": "Diagnóstico de performance e potencial de crescimento — varejo nacional",
            "generated_at": generated.isoformat(timespec="seconds"),
            "generated_at_label": generated.strftime("%d/%m/%Y %H:%M"),
            "version": __version__,
            "source": dataset_label,
            "sheet": analysis.loaded.sheet,
            "stores": analysis.totals["stores"],
            "states": int(analysis.by_state["state"].nunique()),
            "regions": int(analysis.by_region["region"].nunique()),
            "currency": "BRL",
            "config_fingerprint": config.fingerprint(),
            "disclaimer": (
                "Dataset anonimizado e com ruído calibrado para publicação: identificadores "
                "são pseudônimos e valores absolutos não correspondem ao extrato original. "
                "A estrutura estatística foi validada (ver docs/dados.md)."
            ),
        },
        "kpis": _kpis(analysis),
        "quality": {
            **analysis.quality.summary(),
            "checks": frame_to_records(analysis.quality.to_frame()),
        },
        "tables": {
            "top_opportunities": frame_to_records(opportunities),
            "top_risks": frame_to_records(risks),
            "priorities": frame_to_records(priorities),
            "stores": frame_to_records(_slim(states_frame, STORE_COLUMNS)),
            "productivity_super": frame_to_records(super_stores),
            "productivity_sub": frame_to_records(sub_stores),
            "drivers": frame_to_records(analysis.drivers),
            "by_state": frame_to_records(analysis.by_state),
            "by_region": frame_to_records(analysis.by_region),
            "peer_bands": frame_to_records(peer_bands),
        },
        "potential": _potential_payload(analysis),
        "data_dictionary": [
            {
                "column": spec.name,
                "label": spec.label,
                "unit": spec.unit,
                "kind": spec.kind,
                "description": spec.description,
            }
            for spec in COLUMNS
        ],
    }
