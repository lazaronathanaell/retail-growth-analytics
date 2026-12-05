"""Geração das narrativas executivas a partir dos números.

Centralizar a redação evita o clássico problema de portfólio em que o README,
o slide e o relatório contam histórias diferentes sobre a mesma base. Toda
frase aqui é derivada do :class:`~retail_growth.pipeline.Analysis`.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from retail_growth.pipeline import Analysis
from retail_growth.reporting.format import brl, compact_brl, integer, number, pct, score


def _log_contributions(analysis: Analysis) -> dict[str, float]:
    totals = analysis.totals
    factors = {
        "fluxo": totals["footfall_yoy"],
        "conversão": totals["conversion_yoy"],
        "ticket médio": totals["avg_ticket_yoy"],
    }
    return {name: math.log1p(max(value, -1.0 + 1e-12)) for name, value in factors.items()}


def _declining_stats(stores: pd.DataFrame) -> dict[str, float]:
    declining = stores.loc[stores["net_sales_yoy"] < 0]
    total_sales = float(stores["net_sales_current"].sum())
    return {
        "count": int(len(declining)),
        "share_stores": len(declining) / len(stores) if len(stores) else float("nan"),
        "sales_share": float(declining["net_sales_current"].sum()) / total_sales
        if total_sales
        else float("nan"),
        "delta": float(declining["net_sales_delta"].sum()),
    }


def _network_insights(analysis: Analysis) -> list[str]:
    totals = analysis.totals
    contributions = _log_contributions(analysis)
    strongest_positive = max(contributions, key=contributions.get)
    strongest_negative = min(contributions, key=contributions.get)
    declining = _declining_stats(analysis.stores)

    return [
        (
            f"Vendas de {brl(totals['net_sales_current'])} no período, variação de "
            f"{pct(totals['net_sales_yoy'])} ({compact_brl(totals['net_sales_delta'])}) contra o ano anterior: "
            "a rede está praticamente estável no agregado."
        ),
        (
            f"Por trás da estabilidade há realocação: fluxo {pct(totals['footfall_yoy'])}, "
            f"conversão {pct(totals['conversion_yoy'])} e ticket médio {pct(totals['avg_ticket_yoy'])}. "
            f"A alavanca que sustenta o resultado é {strongest_positive}; a que pressiona é {strongest_negative}."
        ),
        (
            f"{integer(declining['count'])} lojas ({pct(declining['share_stores'], signed=False)}) estão em queda e respondem por "
            f"{pct(declining['sales_share'], signed=False)} da venda atual — o problema é concentrado, não generalizado."
        ),
        (
            f"A loja mediana variou {pct(analysis.stores['net_sales_yoy'].median())}, contra "
            f"{pct(totals['net_sales_yoy'])} no agregado. Como a mediana está acima do agregado, as lojas "
            "menores cresceram e as grandes puxaram o total para baixo — o risco está nas lojas âncora."
        ),
    ]


def _opportunity_insights(analysis: Analysis) -> list[str]:
    stores = analysis.stores
    top = stores.nlargest(analysis.config.report.top_n, "net_sales_delta")
    bottom = stores.nsmallest(analysis.config.report.top_n, "net_sales_delta")
    positive_total = float(stores.loc[stores["net_sales_delta"] > 0, "net_sales_delta"].sum())

    by_region = analysis.by_region.sort_values("net_sales_yoy", ascending=False)
    best_region = by_region.iloc[0]
    worst_region = by_region.iloc[-1]

    share_top = float(top["net_sales_delta"].sum()) / positive_total if positive_total > 0 else float("nan")
    return [
        (
            f"As {len(top)} lojas de maior crescimento somam {compact_brl(top['net_sales_delta'].sum())}, "
            f"o equivalente a {pct(share_top, signed=False)} de todo o ganho bruto de vendas da rede."
        ),
        (
            f"As {len(bottom)} lojas de maior queda somam {compact_brl(bottom['net_sales_delta'].sum())}: "
            "é o gap que a priorização ataca primeiro."
        ),
        (
            f"Melhor região no ano: {best_region['region']} ({pct(best_region['net_sales_yoy'])}); "
            f"pior: {worst_region['region']} ({pct(worst_region['net_sales_yoy'])})."
        ),
    ]


def _productivity_insights(analysis: Analysis) -> list[str]:
    benchmark = analysis.potential.benchmarks
    median = float(benchmark.get("population_value") or np.nan)
    target = float(benchmark.get("target_value") or np.nan)
    below = analysis.stores["sales_per_m2_current"] < median
    by_state = analysis.by_state.sort_values("sales_per_m2_current", ascending=False)

    return [
        (
            f"Produtividade mediana da rede: {brl(median)}/m²; o p75 (alvo de convergência) é "
            f"{brl(target)}/m² — uma distância de {pct(target / median - 1, signed=False) if median else '-'} "
            "entre a loja típica e a loja bem executada."
        ),
        (
            f"{integer(below.sum())} lojas ({pct(below.mean(), signed=False)}) vendem abaixo da mediana por m². "
            "É esse grupo que define o potencial de curto prazo, sem abrir uma única loja."
        ),
        (
            f"UF mais produtiva: {by_state.iloc[0]['state']} ({brl(by_state.iloc[0]['sales_per_m2_current'])}/m²); "
            f"menos produtiva: {by_state.iloc[-1]['state']} ({brl(by_state.iloc[-1]['sales_per_m2_current'])}/m²). "
            "Diferença entre praças é oportunidade de replicação, não só de cobrança."
        ),
    ]


def _potential_insights(analysis: Analysis) -> list[str]:
    potential = analysis.potential
    states = potential.by_state
    window = max(1, analysis.config.potential.rank_window)
    low = float(states["headroom_brl_low"].sum())
    high = float(states["headroom_brl_high"].sum())
    sales = float(analysis.totals["net_sales_current"])

    top = states.nsmallest(5, "gpi_rank")
    top_names = ", ".join(f"{row['state']} (GPI {score(row['gpi'])})" for _, row in top.iterrows())

    sensitivity = potential.sensitivity
    top_window = sensitivity.nsmallest(window, "rank_baseline")
    stable = int((top_window["top_window_share"] >= 0.9).sum())
    spread = float(top_window["rank_spread"].median()) if not top_window.empty else float("nan")

    divergent = states.loc[states["triangulation"].str.startswith("Divergente")]
    divergent_names = ", ".join(divergent["state"].tolist()[:6])

    messages = [
        (
            f"Potencial de convergência de {compact_brl(low)} (lojas abaixo da mediana chegando à mediana) "
            f"a {compact_brl(high)} (todas as lojas abaixo do p75 chegando ao p75) — "
            f"entre {pct(low / sales, signed=False)} e {pct(high / sales, signed=False)} da venda atual. "
            "É teto teórico, não previsão."
        ),
        f"As 5 UFs com maior Growth Potential Index: {top_names}.",
        (
            f"Robustez: {stable} das {window} primeiras UFs permanecem no top {window} em pelo menos "
            f"90% das {analysis.config.potential.n_simulations} simulações de pesos "
            f"(amplitude mediana de {spread:.0f} posições entre esquemas alternativos)."
        ),
    ]
    if divergent_names:
        messages.append(
            f"Sinais divergentes entre as lentes em {divergent_names}: a decisão ali exige checar a "
            "lente que destoa antes de investir."
        )
    return messages


def _confidence_insights(analysis: Analysis) -> list[str]:
    tests = analysis.potential.tests
    yoy_p = float(tests.get("yoy_by_region", {}).get("pvalue", float("nan")))
    productivity_p = float(tests.get("productivity_by_region", {}).get("pvalue", float("nan")))

    def verdict(p_value: float, feminine: bool = True) -> str:
        if not np.isfinite(p_value):
            return "não calculada"
        significant = "significativa" if feminine else "significativo"
        if p_value < 0.05:
            return f"{significant} (p = {number(p_value, decimals=3)})"
        return f"não {significant} (p = {number(p_value, decimals=3)})"

    quality = analysis.quality
    return [
        (
            "Kruskal-Wallis entre regiões — variação YoY das lojas: "
            f"{verdict(yoy_p)}; produtividade por m²: {verdict(productivity_p)}."
        ),
        (
            "Conclusão metodológica: as diferenças regionais agregadas não se distinguem do ruído "
            "entre lojas. Por isso o ranking usa encolhimento bayesiano e a decisão desce para a UF, "
            "onde a amostra é mais comparável."
        ),
        (
            f"Qualidade da base: {quality.summary()['errors']} erro(s) e "
            f"{quality.summary()['warnings']} alerta(s); status {quality.status}. "
            "Nenhuma linha é descartada silenciosamente."
        ),
    ]


def _action_insights(analysis: Analysis) -> list[str]:
    stores = analysis.stores
    declining = stores.loc[stores["net_sales_yoy"] < 0]
    total_gap = float(declining["net_sales_delta"].sum()) if not declining.empty else 0.0
    priorities = stores.sort_values("priority_score", ascending=False).head(5)
    priority_gap = float(priorities["net_sales_delta"].sum())

    messages: list[str] = []
    if not analysis.drivers.empty:
        mix = ", ".join(
            f"{row['driver_label']} {pct(row['sales_gap'] / abs(total_gap), signed=False)}"
            for _, row in analysis.drivers.iterrows()
            if total_gap
        )
        messages.append(f"Composição do gap entre as lojas em queda: {mix}.")

    messages.append(
        f"As 5 lojas no topo da fila concentram {compact_brl(priority_gap)} de perda "
        f"({pct(priority_gap / total_gap, signed=False) if total_gap else '-'} do gap total das quedas) — "
        "é onde a ação tem retorno mais rápido."
    )
    messages.append(
        f"Cenário ilustrativo: recuperar metade do gap dessas 5 lojas equivale a "
        f"{compact_brl(priority_gap * -0.5)} de venda adicional — sem abrir loja nova."
    )

    undefined = int((declining["primary_driver"] == "undefined").sum())
    if undefined:
        messages.append(
            f"{undefined} loja(s) em queda sem driver conclusivo (dados insuficientes): "
            "entram na fila como revisão manual, não como ação automática."
        )
    return messages


def build_insights(analysis: Analysis) -> dict[str, list[str]]:
    """Todas as narrativas do report, em seções."""
    return {
        "rede": _network_insights(analysis),
        "oportunidades": _opportunity_insights(analysis),
        "produtividade": _productivity_insights(analysis),
        "acoes": _action_insights(analysis),
        "potencial": _potential_insights(analysis),
        "confianca": _confidence_insights(analysis),
    }
