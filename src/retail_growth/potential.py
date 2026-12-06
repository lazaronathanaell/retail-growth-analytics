"""Triangulação do potencial de crescimento por UF e região.

A pergunta "onde crescer?" não tem resposta confiável com uma única métrica.
Este módulo combina **três lentes independentes** e verifica se elas concordam:

1. **Momento** — a demanda está subindo ou caindo? (YoY encolhido por tamanho
   de amostra, com intervalo de confiança por bootstrap).
2. **Folga de produtividade** — quanto de venda existe "no papel" se as lojas
   abaixo do benchmark chegarem à mediana (piso) ou ao p75 (alvo) nacional?
3. **Risco** — a praça é instável ou concentrada em poucas lojas?

As lentes são normalizadas por *rank percentual* e combinadas num
``Growth Potential Index`` (GPI). Como todo índice ponderado é uma escolha, o
resultado vem acompanhado de **análise de sensibilidade**: pesos alternativos,
pesos por entropia e 2.000 sorteios Dirichlet para medir a estabilidade do
ranking. Um ranking que sobrevive a isso é defensável em comitê.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from retail_growth.aggregate import summarize, totals
from retail_growth.config import AnalysisConfig
from retail_growth.labels import QUADRANTS, RATING_LABELS
from retail_growth.stats import (
    benjamini_hochberg,
    bootstrap_ratio_ci,
    bootstrap_ratio_test,
    entropy_weights,
    kruskal_h,
    percentile_rank,
    shrink_toward,
)

#: Quantis aceitos na configuração.
QUANTILES: dict[str, float] = {"p25": 0.25, "p50": 0.50, "median": 0.50, "p75": 0.75, "p90": 0.90}

#: Nomes das lentes (usado nos textos de divergência).
LENS_LABELS = {"momentum": "Momento", "headroom": "Folga", "risk": "Risco"}


@dataclass
class PotentialResult:
    """Saída completa da triangulação."""

    by_state: pd.DataFrame
    by_region: pd.DataFrame
    sensitivity: pd.DataFrame
    benchmarks: dict[str, Any]
    tests: dict[str, dict[str, float]]
    region_ci: pd.DataFrame = field(default_factory=pd.DataFrame)
    weights_used: dict[str, float] = field(default_factory=dict)
    top_set_overlap: float = float("nan")


# ---------------------------------------------------------------------------
# Benchmarks e folga
# ---------------------------------------------------------------------------
def _resolve_quantile(name: str) -> float:
    try:
        return QUANTILES[name]
    except KeyError as exc:  # pragma: no cover - config já valida
        raise ValueError(f"Quantil inválido: {name!r}") from exc


def productivity_benchmarks(stores: pd.DataFrame, config: AnalysisConfig) -> dict[str, Any]:
    """Quantis nacionais de venda/m² usados como piso e alvo de convergência."""
    productivity = stores["sales_per_m2_current"].dropna()
    if productivity.empty:
        return {
            "base_name": config.potential.benchmark_base,
            "target_name": config.potential.benchmark_target,
            "base_value": float("nan"),
            "target_value": float("nan"),
            "n_stores": 0,
        }

    base = float(productivity.quantile(_resolve_quantile(config.potential.benchmark_base)))
    target = float(productivity.quantile(_resolve_quantile(config.potential.benchmark_target)))
    # Garante piso <= alvo mesmo se a configuração vier invertida.
    low, high = sorted((base, target))
    return {
        "base_name": config.potential.benchmark_base,
        "target_name": config.potential.benchmark_target,
        "base_value": low,
        "target_value": high,
        "population_value": float(productivity.median()),
        "n_stores": int(productivity.size),
    }


def _headroom_table(
    stores: pd.DataFrame,
    key: str,
    *,
    base_value: float,
    target_value: float,
) -> pd.DataFrame:
    """Folga de venda (R$) por recorte: quanto falta para as lojas atingirem o benchmark."""
    rows: list[dict[str, Any]] = []
    for group_key, group in stores.groupby(key, dropna=False):
        productivity = group["sales_per_m2_current"]
        area = group["area_m2"].where(group["area_valid"])
        sales = float(group["net_sales_current"].sum())

        gap_low = float(((base_value - productivity).clip(lower=0) * area).fillna(0.0).sum())
        gap_high = float(((target_value - productivity).clip(lower=0) * area).fillna(0.0).sum())
        rows.append(
            {
                key: group_key,
                "stores_below_base": int((productivity < base_value).sum()),
                "stores_below_share": float((productivity < base_value).mean())
                if len(group)
                else float("nan"),
                "headroom_brl_low": gap_low,
                "headroom_brl_high": gap_high,
                "headroom_pct_low": gap_low / sales if sales else float("nan"),
                "headroom_pct_high": gap_high / sales if sales else float("nan"),
            }
        )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Risco
# ---------------------------------------------------------------------------
def _risk_table(stores: pd.DataFrame, key: str) -> pd.DataFrame:
    """Dispersão do YoY, concentração de vendas e peso das lojas em queda."""
    rows: list[dict[str, Any]] = []
    for group_key, group in stores.groupby(key, dropna=False):
        yoy = group["net_sales_yoy"].dropna()
        sales = group["net_sales_current"]
        total_sales = float(sales.sum())

        iqr = float(yoy.quantile(0.75) - yoy.quantile(0.25)) if yoy.size > 1 else 0.0
        if total_sales > 0:
            shares = sales / total_sales
            hhi = float((shares**2).sum())
            declining = float(sales.where(group["net_sales_yoy"] < 0, 0.0).sum())
            decline_share = declining / total_sales
        else:
            hhi = float("nan")
            decline_share = float("nan")

        rows.append(
            {
                key: group_key,
                "yoy_iqr": iqr,
                "sales_hhi": hhi,
                "decline_revenue_share": decline_share,
                "declining_stores_share": float((group["net_sales_yoy"] < 0).mean()),
            }
        )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Scores
# ---------------------------------------------------------------------------
def _rating(score: pd.Series) -> pd.Series:
    """Tercil fixo (0-33 / 33-67 / 67-100) para rótulos legíveis."""
    out = pd.Series("na", index=score.index, dtype="object")
    valid = score.notna()
    out[valid & (score >= 200 / 3)] = "high"
    out[valid & (score >= 100 / 3) & (score < 200 / 3)] = "mid"
    out[valid & (score < 100 / 3)] = "low"
    return out


def _quadrant(momentum_score: float, headroom_score: float) -> str:
    if pd.isna(momentum_score) or pd.isna(headroom_score):
        return "restructure"
    high_momentum = momentum_score >= 50.0
    high_headroom = headroom_score >= 50.0
    if high_momentum and high_headroom:
        return "accelerate"
    if not high_momentum and high_headroom:
        return "recover"
    if high_momentum and not high_headroom:
        return "sustain"
    return "restructure"


def _triangulation(row: pd.Series) -> dict[str, str]:
    """Compara as três lentes e explicita onde elas divergem."""
    lenses = {
        "momentum": bool(row["momentum_score"] >= 50.0),
        "headroom": bool(row["headroom_score"] >= 50.0),
        "risk": bool(row["risk_score"] <= 50.0),
    }
    favorable = sum(lenses.values())
    if favorable == 3:
        label, note = "Consistente (favorável)", ""
    elif favorable == 0:
        label, note = "Consistente (desfavorável)", ""
    elif favorable == 2:
        label = "Convergente (2 de 3)"
        note = f"lente fora da maioria: {LENS_LABELS[_odd_one(lenses, True)]}"
    else:
        label = "Divergente (1 de 3)"
        note = f"única lente favorável: {LENS_LABELS[_odd_one(lenses, False)]}"
    return {"triangulation": label, "divergence_note": note}


def _odd_one(lenses: dict[str, bool], majority: bool) -> str:
    for name, value in lenses.items():
        if value != majority:
            return name
    return "momentum"  # pragma: no cover


def _add_scores(
    table: pd.DataFrame,
    config: AnalysisConfig,
    *,
    prior_yoy: float,
) -> pd.DataFrame:
    """Normaliza as lentes em 0-100 e combina no GPI."""
    out = table.copy()
    potential = config.potential

    out["shrunk_yoy"] = shrink_toward(out["net_sales_yoy"], out["stores"], prior_yoy, potential.shrinkage_k)
    out["momentum_score"] = percentile_rank(out["shrunk_yoy"])
    out["headroom_score"] = percentile_rank(out["headroom_pct_high"])

    risk_components = pd.DataFrame(
        {
            "iqr": percentile_rank(out["yoy_iqr"]),
            "hhi": percentile_rank(out["sales_hhi"]),
            "decline": percentile_rank(out["decline_revenue_share"]),
        },
        index=out.index,
    )
    out["risk_score"] = risk_components.mean(axis=1)

    weights = potential.weights
    out["gpi"] = (
        weights[0] * out["momentum_score"]
        + weights[1] * out["headroom_score"]
        + weights[2] * (100.0 - out["risk_score"])
    )
    out["gpi_rank"] = out["gpi"].rank(ascending=False, method="min").astype("Int64")

    out["momentum_rating"] = _rating(out["momentum_score"]).map(RATING_LABELS)
    out["headroom_rating"] = _rating(out["headroom_score"]).map(RATING_LABELS)
    out["risk_rating"] = _rating(out["risk_score"]).map(RATING_LABELS)

    out["quadrant"] = [
        _quadrant(m, h) for m, h in zip(out["momentum_score"], out["headroom_score"], strict=True)
    ]
    out["quadrant_label"] = out["quadrant"].map({k: v["label"] for k, v in QUADRANTS.items()})
    out["quadrant_action"] = out["quadrant"].map({k: v["action"] for k, v in QUADRANTS.items()})

    triangulation = out.apply(_triangulation, axis=1, result_type="expand")
    out["triangulation"] = triangulation["triangulation"]
    out["divergence_note"] = triangulation["divergence_note"]

    window = potential.rank_window
    out["priority"] = np.select(
        [out["gpi_rank"] <= window, out["gpi_rank"] <= 2 * window],
        ["Alta", "Média"],
        default="Baixa",
    )
    return out


# ---------------------------------------------------------------------------
# Sensibilidade
# ---------------------------------------------------------------------------
def _rank_desc_1d(scores: np.ndarray) -> np.ndarray:
    order = np.argsort(-scores, kind="stable")
    ranks = np.empty(scores.size, dtype="float64")
    ranks[order] = np.arange(1, scores.size + 1)
    return ranks


def _rank_desc_2d(scores: np.ndarray) -> np.ndarray:
    order = np.argsort(-scores, axis=0, kind="stable")
    ranks = np.empty_like(order, dtype="float64")
    positions = np.arange(1, scores.shape[0] + 1).reshape(-1, 1)
    np.put_along_axis(ranks, order, np.broadcast_to(positions, order.shape), axis=0)
    return ranks


def _sensitivity(table: pd.DataFrame, config: AnalysisConfig) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Robustez do ranking a diferentes pesos e a sorteios Dirichlet."""
    potential = config.potential
    indicators = np.column_stack(
        [
            table["momentum_score"].to_numpy(dtype="float64"),
            table["headroom_score"].to_numpy(dtype="float64"),
            100.0 - table["risk_score"].to_numpy(dtype="float64"),
        ]
    )

    entropy = entropy_weights(pd.DataFrame(indicators, columns=["momentum", "headroom", "safety"]))
    schemes = {
        "baseline": np.array(potential.weights, dtype="float64"),
        "equal": np.array([1 / 3, 1 / 3, 1 / 3]),
        "momentum_heavy": np.array([0.60, 0.20, 0.20]),
        "headroom_heavy": np.array([0.20, 0.60, 0.20]),
        "entropy": entropy,
    }

    ranks = pd.DataFrame({"state": table["state"].to_numpy()})
    for name, weights in schemes.items():
        ranks[f"rank_{name}"] = _rank_desc_1d(indicators @ weights)

    if potential.n_simulations > 0:
        rng = np.random.default_rng(potential.seed)
        draws = rng.dirichlet(np.ones(3), size=potential.n_simulations)  # (sims, 3)
        simulated = indicators @ draws.T  # (states, sims)
        simulated_ranks = _rank_desc_2d(simulated)
        ranks["rank_mc_median"] = np.median(simulated_ranks, axis=1)
        ranks["rank_mc_p10"] = np.quantile(simulated_ranks, 0.10, axis=1)
        ranks["rank_mc_p90"] = np.quantile(simulated_ranks, 0.90, axis=1)
        window = potential.rank_window
        ranks["top_window_share"] = (simulated_ranks <= window).mean(axis=1)
    else:  # pragma: no cover - caminho desativado na configuração padrão
        ranks["rank_mc_median"] = np.nan
        ranks["rank_mc_p10"] = np.nan
        ranks["rank_mc_p90"] = np.nan
        ranks["top_window_share"] = np.nan

    rank_columns = [c for c in ranks.columns if c.startswith("rank_")]
    ranks["rank_spread"] = ranks[rank_columns].max(axis=1) - ranks[rank_columns].min(axis=1)
    return ranks, pd.DataFrame(
        [
            {"scheme": name, **dict(zip(["momentum", "headroom", "safety"], w, strict=True))}
            for name, w in schemes.items()
        ]
    )


# ---------------------------------------------------------------------------
# Incerteza do rank (reamostragem de lojas + pesos)
# ---------------------------------------------------------------------------
def _percentile_rank_1d(values: np.ndarray) -> np.ndarray:
    """Rank percentual 0-100 de um vetor, com empates na média."""
    out = np.full(values.shape, np.nan, dtype="float64")
    valid = np.isfinite(values)
    sample = values[valid]
    if sample.size == 0:
        return out
    if sample.size == 1:
        out[valid] = 50.0
        return out

    order = np.argsort(sample, kind="stable")
    ordered = sample[order]
    ranks = np.empty(sample.size, dtype="float64")
    position = 0
    while position < sample.size:
        end = position
        while end + 1 < sample.size and ordered[end + 1] == ordered[position]:
            end += 1
        average_rank = (position + end) / 2.0 + 1.0
        ranks[order[position : end + 1]] = average_rank
        position = end + 1

    out[valid] = (ranks - 1.0) / (sample.size - 1.0) * 100.0
    return out


def _bootstrap_ranks(
    stores: pd.DataFrame,
    state_names: list[str],
    *,
    target_value: float,
    prior_yoy: float,
    baseline_rank: np.ndarray,
    config: AnalysisConfig,
) -> tuple[pd.DataFrame, float]:
    """Distribuição do rank quando **as lojas** mudam (bootstrap) e os pesos variam.

    A sensibilidade de pesos diz "o rank muda se eu mudar de opinião"; esta diz
    "o rank muda se outra amostra de lojas tivesse sido observada". Combinar as
    duas é a etapa de robustez que o manual de indicadores compostos recomenda.

    Retorna a tabela por UF e a **sobreposição média do top-N** entre o ranking
    base e cada reamostra — uma medida de "o shortlist se mantém?".
    """
    columns = ["state", "rank_boot_median", "rank_boot_p10", "rank_boot_p90", "top_share_boot"]
    potential = config.potential
    n_boot = potential.n_bootstrap
    if n_boot <= 0 or len(state_names) < 2:
        return pd.DataFrame(columns=columns), float("nan")

    rng = np.random.default_rng(potential.seed + 11)
    weights = rng.dirichlet(np.ones(3), size=n_boot)  # (boot, 3): momento, folga, segurança
    count = len(state_names)
    k = potential.shrinkage_k

    momentum = np.zeros((count, n_boot))
    headroom = np.zeros((count, n_boot))
    dispersion = np.zeros((count, n_boot))
    concentration = np.zeros((count, n_boot))
    decline = np.zeros((count, n_boot))

    for index, state in enumerate(state_names):
        group = stores.loc[stores["state"] == state]
        n = len(group)
        sales = group["net_sales_current"].to_numpy(dtype="float64")
        previous = group["net_sales_previous"].to_numpy(dtype="float64")
        yoy = group["net_sales_yoy"].to_numpy(dtype="float64")
        area = group["area_m2"].where(group["area_valid"]).fillna(0.0).to_numpy(dtype="float64")
        productivity = group["sales_per_m2_current"].to_numpy(dtype="float64")

        picks = rng.integers(0, n, size=(n_boot, n))
        sales_sum = sales[picks].sum(axis=1)
        previous_sum = previous[picks].sum(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            yoy_boot = np.where(previous_sum > 0, sales_sum / previous_sum - 1.0, np.nan)
        weight = n / (n + k)
        momentum[index] = weight * yoy_boot + (1.0 - weight) * prior_yoy

        gap = np.where(np.isfinite(productivity), np.maximum(0.0, target_value - productivity), 0.0)
        gap = gap * area
        with np.errstate(divide="ignore", invalid="ignore"):
            headroom[index] = np.where(sales_sum > 0, gap[picks].sum(axis=1) / sales_sum, np.nan)

        sampled_yoy = yoy[picks]
        with np.errstate(invalid="ignore", divide="ignore"):
            dispersion[index] = np.nanquantile(sampled_yoy, 0.75, axis=1) - np.nanquantile(
                sampled_yoy, 0.25, axis=1
            )
        with np.errstate(divide="ignore", invalid="ignore"):
            shares = np.where(sales_sum[:, None] > 0, sales[picks] / sales_sum[:, None], np.nan)
        concentration[index] = np.nansum(shares**2, axis=1)
        declined = np.where(sampled_yoy < 0, sales[picks], 0.0)
        with np.errstate(divide="ignore", invalid="ignore"):
            decline[index] = np.where(sales_sum > 0, declined.sum(axis=1) / sales_sum, np.nan)

    rank_matrix = np.empty((count, n_boot), dtype="float64")
    for replicate in range(n_boot):
        momentum_score = _percentile_rank_1d(momentum[:, replicate])
        headroom_score = _percentile_rank_1d(headroom[:, replicate])
        risk_score = (
            _percentile_rank_1d(dispersion[:, replicate])
            + _percentile_rank_1d(concentration[:, replicate])
            + _percentile_rank_1d(decline[:, replicate])
        ) / 3.0
        gpi = (
            weights[replicate, 0] * momentum_score
            + weights[replicate, 1] * headroom_score
            + weights[replicate, 2] * (100.0 - risk_score)
        )
        rank_matrix[:, replicate] = _rank_desc_1d(gpi)

    window = potential.rank_window
    baseline_top = set(np.where(baseline_rank <= window)[0].tolist())
    overlaps = []
    for replicate in range(n_boot):
        simulated_top = set(np.where(rank_matrix[:, replicate] <= window)[0].tolist())
        union = baseline_top | simulated_top
        overlaps.append(len(baseline_top & simulated_top) / len(union) if union else 1.0)
    top_set_overlap = float(np.mean(overlaps)) if overlaps else float("nan")

    return (
        pd.DataFrame(
            {
                "state": state_names,
                "rank_boot_median": np.median(rank_matrix, axis=1),
                "rank_boot_p10": np.quantile(rank_matrix, 0.10, axis=1),
                "rank_boot_p90": np.quantile(rank_matrix, 0.90, axis=1),
                "top_share_boot": (rank_matrix <= window).mean(axis=1),
            }
        ),
        top_set_overlap,
    )


# ---------------------------------------------------------------------------
# Região
# ---------------------------------------------------------------------------
def _weighted_average(values: pd.Series, weights: pd.Series) -> float:
    mask = values.notna() & weights.notna() & (weights > 0)
    if not mask.any():
        return float("nan")
    return float(np.average(values[mask], weights=weights[mask]))


def _region_table(
    stores: pd.DataFrame,
    states: pd.DataFrame,
    config: AnalysisConfig,
) -> pd.DataFrame:
    """Consolida a triangulação estadual em regiões, ponderando por venda."""
    region_agg = summarize(stores, "region")

    potential_by_region = (
        states.groupby("region", dropna=False)
        .agg(
            potential_brl_low=("headroom_brl_low", "sum"),
            potential_brl_high=("headroom_brl_high", "sum"),
            state_count=("state", "count"),
        )
        .reset_index()
    )

    rows: list[dict[str, Any]] = []
    for _, region_row in region_agg.iterrows():
        region = region_row["region"]
        subset = states.loc[states["region"] == region]
        weights = subset["net_sales_current"]
        scores = {
            "momentum_score": _weighted_average(subset["momentum_score"], weights),
            "headroom_score": _weighted_average(subset["headroom_score"], weights),
            "risk_score": _weighted_average(subset["risk_score"], weights),
        }
        gpi = _weighted_average(subset["gpi"], weights)
        top_states = subset.sort_values("gpi", ascending=False)["state"].head(3).tolist()
        rows.append(
            {
                "region": region,
                **scores,
                "gpi": gpi,
                "top_states": ", ".join(top_states),
                "accelerate": int((subset["quadrant"] == "accelerate").sum()),
                "recover": int((subset["quadrant"] == "recover").sum()),
                "sustain": int((subset["quadrant"] == "sustain").sum()),
                "restructure": int((subset["quadrant"] == "restructure").sum()),
            }
        )

    region_scores = pd.DataFrame(rows)
    # GPI da região é recalculado a partir dos scores ponderados (coerência interna).
    region_scores["gpi"] = (
        config.potential.weight_momentum * region_scores["momentum_score"]
        + config.potential.weight_headroom * region_scores["headroom_score"]
        + config.potential.weight_risk * (100.0 - region_scores["risk_score"])
    )
    region_scores["gpi_rank"] = region_scores["gpi"].rank(ascending=False, method="min").astype("Int64")
    region_scores["momentum_rating"] = _rating(region_scores["momentum_score"]).map(RATING_LABELS)
    region_scores["headroom_rating"] = _rating(region_scores["headroom_score"]).map(RATING_LABELS)
    region_scores["risk_rating"] = _rating(region_scores["risk_score"]).map(RATING_LABELS)
    region_scores["quadrant"] = [
        _quadrant(m, h)
        for m, h in zip(region_scores["momentum_score"], region_scores["headroom_score"], strict=True)
    ]
    region_scores["quadrant_label"] = region_scores["quadrant"].map(
        {k: v["label"] for k, v in QUADRANTS.items()}
    )

    summary = region_agg.merge(region_scores, on="region", how="left").merge(
        potential_by_region, on="region", how="left"
    )
    summary["potential_pct_low"] = summary["potential_brl_low"] / summary["net_sales_current"]
    summary["potential_pct_high"] = summary["potential_brl_high"] / summary["net_sales_current"]
    return summary.sort_values("gpi", ascending=False, na_position="last").reset_index(drop=True)


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------
def build_potential(stores: pd.DataFrame, config: AnalysisConfig) -> PotentialResult:
    """Executa a triangulação completa e devolve todas as tabelas do relatório."""
    benchmarks = productivity_benchmarks(stores, config)
    base_value = float(benchmarks["base_value"])
    target_value = float(benchmarks["target_value"])
    prior_yoy = float(totals(stores)["net_sales_yoy"])

    state_base = summarize(stores, "state")
    region_by_state = stores.groupby("state", dropna=False)["region"].first().rename("region").reset_index()
    state_base = state_base.merge(region_by_state, on="state", how="left")
    state_base = state_base.merge(
        _headroom_table(stores, "state", base_value=base_value, target_value=target_value),
        on="state",
        how="left",
    )
    state_base = state_base.merge(_risk_table(stores, "state"), on="state", how="left")
    median_yoy = stores.groupby("state")["net_sales_yoy"].median().rename("median_store_yoy").reset_index()
    state_base = state_base.merge(median_yoy, on="state", how="left")

    # Intervalo de confiança e teste por UF: reamostragem de lojas.
    intervals = []
    for state, group in stores.groupby("state"):
        current = group["net_sales_current"].to_numpy()
        previous = group["net_sales_previous"].to_numpy()
        ci = bootstrap_ratio_ci(
            current,
            previous,
            n_boot=1000,
            seed=config.potential.seed,
        )
        p_value = (
            bootstrap_ratio_test(
                current,
                previous,
                null_value=prior_yoy,
                n_boot=1000,
                seed=config.potential.seed + 3,
            )
            if len(group) >= config.potential.min_test_stores
            else float("nan")
        )
        intervals.append(
            {
                "state": state,
                "yoy_ci_low": ci["low"],
                "yoy_ci_high": ci["high"],
                "p_value": p_value,
            }
        )
    state_base = state_base.merge(pd.DataFrame(intervals), on="state", how="left")
    state_base["p_adjusted"] = benjamini_hochberg(state_base["p_value"])
    state_base["differs_from_network"] = state_base["p_adjusted"] < config.potential.fdr_alpha

    states = _add_scores(state_base, config, prior_yoy=prior_yoy)
    sensitivity, weights_used = _sensitivity(states, config)

    # Separa a sensibilidade de pesos da incerteza de amostragem, e combina as duas.
    sensitivity = sensitivity.rename(
        columns={
            "rank_mc_median": "rank_weights_median",
            "rank_mc_p10": "rank_weights_p10",
            "rank_mc_p90": "rank_weights_p90",
            "top_window_share": "top_share_weights",
        }
    )
    bootstrap, top_set_overlap = _bootstrap_ranks(
        stores,
        states["state"].tolist(),
        target_value=target_value,
        prior_yoy=prior_yoy,
        baseline_rank=states["gpi_rank"].to_numpy(dtype="float64"),
        config=config,
    )
    sensitivity = sensitivity.merge(bootstrap, on="state", how="left")
    sensitivity["rank_mc_median"] = sensitivity["rank_boot_median"]
    sensitivity["rank_mc_p10"] = sensitivity["rank_boot_p10"]
    sensitivity["rank_mc_p90"] = sensitivity["rank_boot_p90"]
    sensitivity["top_window_share"] = sensitivity["top_share_boot"]
    states = states.merge(sensitivity, on="state", how="left")

    regions = _region_table(stores, states, config)

    tests = {
        "yoy_by_region": kruskal_h(
            {str(region): group["net_sales_yoy"] for region, group in stores.groupby("region", dropna=False)}
        ),
        "productivity_by_region": kruskal_h(
            {
                str(region): group["sales_per_m2_current"]
                for region, group in stores.groupby("region", dropna=False)
            }
        ),
    }

    region_rows = []
    for region, group in stores.groupby("region", dropna=False):
        ci = bootstrap_ratio_ci(
            group["net_sales_current"].to_numpy(),
            group["net_sales_previous"].to_numpy(),
            n_boot=1000,
            seed=config.potential.seed + 1,
        )
        region_rows.append(
            {"region": region, "yoy": ci["point"], "yoy_ci_low": ci["low"], "yoy_ci_high": ci["high"]}
        )

    return PotentialResult(
        by_state=states.sort_values("gpi", ascending=False, na_position="last").reset_index(drop=True),
        by_region=regions,
        sensitivity=sensitivity,
        benchmarks=benchmarks,
        tests=tests,
        region_ci=pd.DataFrame(region_rows),
        weights_used={row["scheme"]: row for row in weights_used.to_dict(orient="records")},
        top_set_overlap=top_set_overlap,
    )
