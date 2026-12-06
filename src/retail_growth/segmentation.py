"""Segmentação: driver da variação, benchmark de produtividade e priorização.

Esta camada transforma métricas em **decisão**: quem está acima/abaixo do
benchmark, qual alavanca explica a queda e em que ordem atacar.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from retail_growth.config import AnalysisConfig
from retail_growth.labels import DRIVER_ACTIONS, DRIVER_LABELS
from retail_growth.metrics import CONTRIBUTION_COLUMNS

#: Mapa coluna de contribuição -> chave de driver.
_CONTRIBUTION_TO_DRIVER: dict[str, str] = {
    "contrib_footfall": "footfall",
    "contrib_conversion": "conversion",
    "contrib_avg_ticket": "avg_ticket",
}

FLAG_SUPER = "super"
FLAG_SUB = "sub"
FLAG_NEUTRAL = "neutral"
FLAG_MISSING = "na"

FLAG_LABELS: dict[str, str] = {
    FLAG_SUPER: "Superperforming",
    FLAG_SUB: "Subperforming",
    FLAG_NEUTRAL: "Neutro",
    FLAG_MISSING: "Sem dado",
}


def relative_gap(values: pd.Series, benchmark: pd.Series) -> pd.Series:
    """Desvio relativo em relação a um benchmark (``NaN`` se o benchmark for 0)."""
    return values / benchmark.replace(0, np.nan) - 1.0


def flag_from_gap(gaps: pd.Series, threshold_pct: float) -> pd.Series:
    """Classifica desvios em ``super`` / ``sub`` / ``neutral`` / ``na``.

    O limiar é inclusivo nos dois extremos: exatamente ``+threshold`` conta como
    superperformance e exatamente ``-threshold`` como subperformance.
    """
    conditions = [gaps.isna(), gaps >= threshold_pct, gaps <= -threshold_pct]
    choices = [FLAG_MISSING, FLAG_SUPER, FLAG_SUB]
    return pd.Series(np.select(conditions, choices, default=FLAG_NEUTRAL), index=gaps.index, dtype="object")


def add_productivity_flags(frame: pd.DataFrame, threshold_pct: float) -> pd.DataFrame:
    """Compara a venda/m² de cada loja com a mediana da UF, da região e da rede.

    Usar a **mediana** (e não a média) protege o benchmark de lojas extremas —
    que são justamente as que queremos identificar.
    """
    out = frame.copy()

    out["benchmark_national"] = out["sales_per_m2_current"].median(skipna=True)
    out["benchmark_state"] = out.groupby("state")["sales_per_m2_current"].transform("median")
    out["benchmark_region"] = out.groupby("region")["sales_per_m2_current"].transform("median")

    out["sales_per_m2_vs_national"] = relative_gap(out["sales_per_m2_current"], out["benchmark_national"])
    out["sales_per_m2_vs_state"] = relative_gap(out["sales_per_m2_current"], out["benchmark_state"])
    out["sales_per_m2_vs_region"] = relative_gap(out["sales_per_m2_current"], out["benchmark_region"])

    out["productivity_flag_vs_state"] = flag_from_gap(out["sales_per_m2_vs_state"], threshold_pct)
    out["productivity_flag_vs_region"] = flag_from_gap(out["sales_per_m2_vs_region"], threshold_pct)
    out["productivity_flag_vs_national"] = flag_from_gap(out["sales_per_m2_vs_national"], threshold_pct)
    return out


def add_primary_driver(frame: pd.DataFrame) -> pd.DataFrame:
    """Atribui o driver dominante da variação de vendas por loja.

    Em lojas em queda, o driver é a alavanca com **maior contribuição negativa**
    na decomposição logarítmica (a que mais "puxou" a venda para baixo). Em
    lojas em crescimento, o driver é ``growth``.
    """
    out = frame.copy()
    contributions = out[list(CONTRIBUTION_COLUMNS)]

    worst_column = contributions.idxmin(axis=1)
    has_contribution = contributions.notna().any(axis=1)

    driver = pd.Series("undefined", index=out.index, dtype="object")
    driver[has_contribution] = worst_column[has_contribution].map(_CONTRIBUTION_TO_DRIVER)
    driver[out["net_sales_yoy"].ge(0)] = "growth"

    out["primary_driver"] = driver
    out["driver_label"] = out["primary_driver"].map(DRIVER_LABELS).fillna(DRIVER_LABELS["undefined"])
    out["primary_driver_contribution"] = contributions.min(axis=1, skipna=True)

    # Fração da queda (em log) explicada pelo driver escolhido: 0 a 1.
    negative_total = out["contrib_total"].where(out["contrib_total"] < 0)
    share = out["primary_driver_contribution"] / negative_total
    out["primary_driver_share"] = share.clip(lower=0.0, upper=1.0)
    out["recommended_action"] = out["primary_driver"].map(DRIVER_ACTIONS)
    return out


def add_priority_score(frame: pd.DataFrame, traffic_weight: float) -> pd.DataFrame:
    """Score de priorização: tamanho da perda em R$ ajustado por fluxo atual.

    ``score = max(-delta, 0) × (1 + traffic_weight × ln(1 + fluxo))``

    A lógica: uma perda grande numa loja de alto fluxo é mais rápida de reverter
    do que a mesma perda numa loja de baixo fluxo (há mais gente passando para
    converter). O peso fica em configuração para ser auditável.
    """
    out = frame.copy()
    gap = (-out["net_sales_delta"]).clip(lower=0).fillna(0.0)
    traffic_scale = 1.0 + traffic_weight * np.log1p(out["footfall_current"].clip(lower=0).fillna(0.0))
    out["priority_score"] = gap * traffic_scale
    return out


def add_level_benchmarks(frame: pd.DataFrame, threshold_pct: float) -> pd.DataFrame:
    """Benchmark agregado (UF ou região) contra a mediana da rede.

    Complementa :func:`add_productivity_flags`, que opera no nível da loja:
    aqui a pergunta é "esta praça inteira é mais ou menos produtiva que a rede?".
    """
    out = frame.copy()
    benchmark = float(out["sales_per_m2_current"].median(skipna=True))
    out["benchmark_national"] = benchmark
    out["sales_per_m2_vs_national"] = relative_gap(out["sales_per_m2_current"], out["benchmark_national"])
    out["productivity_flag_vs_national"] = flag_from_gap(out["sales_per_m2_vs_national"], threshold_pct)
    return out


#: Faixas de área usadas para formar grupos comparáveis (m²).
SIZE_BAND_EDGES: tuple[float, ...] = (0.0, 1200.0, 1800.0, 2500.0, float("inf"))
SIZE_BAND_LABELS: tuple[str, ...] = (
    "Até 1.200 m²",
    "1.200–1.800 m²",
    "1.800–2.500 m²",
    "Acima de 2.500 m²",
)
SIZE_BAND_MISSING = "Sem área"


def add_peer_benchmark(
    frame: pd.DataFrame,
    threshold_pct: float,
    *,
    min_peers: int = 8,
) -> pd.DataFrame:
    """Compara cada loja com **lojas parecidas**, não com a UF inteira.

    Uma loja de 900 m² e uma de 3.000 m² têm produtividade estruturalmente
    diferente; usar só a mediana da UF mistura formatos e pune/absolve lojas por
    causa do tamanho. O grupo comparável é ``região × faixa de área``; quando o
    grupo tem menos de ``min_peers`` lojas, cai para a faixa nacional e, por fim,
    para a região — sempre com a mediana do próprio grupo.
    """
    out = frame.copy()
    band = pd.cut(
        out["area_m2"].where(out["area_valid"]),
        bins=list(SIZE_BAND_EDGES),
        labels=list(SIZE_BAND_LABELS),
        right=False,
    )
    out["size_band"] = band.astype("object").fillna(SIZE_BAND_MISSING)

    regional = out.groupby(["region", "size_band"], dropna=False)["sales_per_m2_current"]
    regional_median = regional.transform("median")
    regional_count = regional.transform("count")

    band_median = out.groupby("size_band", dropna=False)["sales_per_m2_current"].transform("median")
    band_count = out.groupby("size_band", dropna=False)["sales_per_m2_current"].transform("count")

    region_median = out.groupby("region", dropna=False)["sales_per_m2_current"].transform("median")

    use_regional = regional_count >= min_peers
    use_band = ~use_regional & (band_count >= min_peers)

    out["benchmark_peer"] = regional_median.where(use_regional)
    out.loc[use_band, "benchmark_peer"] = band_median[use_band]
    out["benchmark_peer"] = out["benchmark_peer"].fillna(region_median)

    out["peer_scope"] = np.select(
        [use_regional, use_band], ["Região + faixa", "Faixa (nacional)"], default="Região"
    )
    out.loc[~out["area_valid"], "peer_scope"] = SIZE_BAND_MISSING

    out["sales_per_m2_vs_peer"] = relative_gap(out["sales_per_m2_current"], out["benchmark_peer"])
    out["productivity_flag_vs_peer"] = flag_from_gap(out["sales_per_m2_vs_peer"], threshold_pct)
    return out


def build_store_table(frame: pd.DataFrame, config: AnalysisConfig) -> pd.DataFrame:
    """Aplica toda a segmentação de loja na ordem correta."""
    out = add_productivity_flags(frame, config.productivity.threshold_pct)
    out = add_peer_benchmark(out, config.productivity.threshold_pct)
    out = add_primary_driver(out)
    out = add_priority_score(out, config.priority.traffic_weight)
    return out


def driver_summary(frame: pd.DataFrame) -> pd.DataFrame:
    """Concentração do gap de vendas por driver (só lojas com queda)."""
    declining = frame.loc[frame["net_sales_yoy"] < 0]
    if declining.empty:
        return pd.DataFrame(
            columns=["primary_driver", "driver_label", "stores", "sales_gap", "gap_per_store"]
        )
    summary = (
        declining.groupby("primary_driver", dropna=False)
        .agg(
            driver_label=("driver_label", "first"),
            stores=("store_id", "count"),
            sales_gap=("net_sales_delta", "sum"),
        )
        .reset_index()
    )
    summary["sales_gap"] = summary["sales_gap"].abs()
    summary["gap_per_store"] = summary["sales_gap"] / summary["stores"]
    return summary.sort_values("sales_gap", ascending=False).reset_index(drop=True)
