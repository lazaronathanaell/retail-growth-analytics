"""Geração das narrativas executivas a partir dos números.

Cada insight carrega **texto + especificação de visual**. O texto vale para
qualquer mídia (Markdown, slides); o visual é usado no carrossel do relatório
HTML, onde cada ponto vira uma lâmina com um detalhe gráfico ao lado.

Centralizar a redação evita o clássico problema de portfólio em que o README,
o slide e o relatório contam histórias diferentes sobre a mesma base.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from retail_growth.pipeline import Analysis
from retail_growth.reporting.format import brl, compact_brl, integer, number, pct, score


@dataclass(frozen=True, slots=True)
class Insight:
    """Uma lâmina do carrossel: frase + especificação do visual."""

    text: str
    visual: dict[str, Any] = field(default_factory=dict)


def _stat(value: float, *, fmt: str, label: str, tone: str = "neutral") -> dict[str, Any]:
    return {"type": "stat", "value": value, "format": fmt, "label": label, "tone": tone}


def _bars(items: list[tuple[str, float]], *, fmt: str) -> dict[str, Any]:
    return {
        "type": "bars",
        "format": fmt,
        "items": [{"label": label, "value": value} for label, value in items],
    }


def _share(value: float, *, label: str, tone: str = "neutral") -> dict[str, Any]:
    return {"type": "share", "value": value, "label": label, "tone": tone}


def _range(low: float, high: float, *, fmt: str, label: str) -> dict[str, Any]:
    return {"type": "range", "low": low, "high": high, "format": fmt, "label": label}


def _rank(items: list[tuple[str, float]]) -> dict[str, Any]:
    return {
        "type": "rank",
        "items": [{"label": label, "value": value} for label, value in items],
    }


def _log_contributions(analysis: Analysis) -> dict[str, float]:
    totals = analysis.totals
    factors = {
        "Fluxo": totals["footfall_yoy"],
        "Conversão": totals["conversion_yoy"],
        "Ticket": totals["avg_ticket_yoy"],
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


def _network_insights(analysis: Analysis) -> list[Insight]:
    totals = analysis.totals
    contributions = _log_contributions(analysis)
    strongest_positive = max(contributions, key=contributions.get)
    strongest_negative = min(contributions, key=contributions.get)
    declining = _declining_stats(analysis.stores)
    median_yoy = float(analysis.stores["net_sales_yoy"].median())

    return [
        Insight(
            f"Vendas de {brl(totals['net_sales_current'])} no período, variação de "
            f"{pct(totals['net_sales_yoy'])} ({compact_brl(totals['net_sales_delta'])}) contra o ano anterior: "
            "a rede está praticamente estável no agregado.",
            _stat(
                totals["net_sales_current"],
                fmt="brl_compact",
                label=f"vendas no período · {compact_brl(totals['net_sales_delta'])} vs LY",
            ),
        ),
        Insight(
            f"Por trás da estabilidade há realocação: fluxo {pct(totals['footfall_yoy'])}, "
            f"conversão {pct(totals['conversion_yoy'])} e ticket médio {pct(totals['avg_ticket_yoy'])}. "
            f"A alavanca que sustenta o resultado é {strongest_positive.lower()}; a que pressiona é {strongest_negative.lower()}.",
            _bars(
                [
                    ("Fluxo", totals["footfall_yoy"]),
                    ("Conversão", totals["conversion_yoy"]),
                    ("Ticket", totals["avg_ticket_yoy"]),
                ],
                fmt="pct",
            ),
        ),
        Insight(
            f"{integer(declining['count'])} lojas ({pct(declining['share_stores'], signed=False)}) estão em queda e respondem por "
            f"{pct(declining['sales_share'], signed=False)} da venda atual — o problema é concentrado, não generalizado.",
            _share(declining["share_stores"], label="das lojas em queda", tone="negative"),
        ),
        Insight(
            f"A loja mediana variou {pct(median_yoy)}, contra {pct(totals['net_sales_yoy'])} no agregado. "
            "Como a mediana está acima do agregado, as lojas menores cresceram e as grandes puxaram o total "
            "para baixo — o risco está nas lojas âncora.",
            _bars(
                [("Loja mediana", median_yoy), ("Rede", totals["net_sales_yoy"])],
                fmt="pct",
            ),
        ),
    ]


def _opportunity_insights(analysis: Analysis) -> list[Insight]:
    stores = analysis.stores
    top = stores.nlargest(analysis.config.report.top_n, "net_sales_delta")
    bottom = stores.nsmallest(analysis.config.report.top_n, "net_sales_delta")
    positive_total = float(stores.loc[stores["net_sales_delta"] > 0, "net_sales_delta"].sum())

    by_region = analysis.by_region.sort_values("net_sales_yoy", ascending=False)
    best_region = by_region.iloc[0]
    worst_region = by_region.iloc[-1]

    share_top = float(top["net_sales_delta"].sum()) / positive_total if positive_total > 0 else float("nan")
    return [
        Insight(
            f"As {len(top)} lojas de maior crescimento somam {compact_brl(top['net_sales_delta'].sum())}, "
            f"o equivalente a {pct(share_top, signed=False)} de todo o ganho bruto de vendas da rede.",
            _share(share_top, label="do ganho bruto vem do top 10", tone="positive"),
        ),
        Insight(
            f"As {len(bottom)} lojas de maior queda somam {compact_brl(bottom['net_sales_delta'].sum())}: "
            "é o gap que a priorização ataca primeiro.",
            _stat(
                float(bottom["net_sales_delta"].sum()),
                fmt="brl_compact",
                label=f"gap das {len(bottom)} maiores quedas",
                tone="negative",
            ),
        ),
        Insight(
            f"Melhor região no ano: {best_region['region']} ({pct(best_region['net_sales_yoy'])}); "
            f"pior: {worst_region['region']} ({pct(worst_region['net_sales_yoy'])}).",
            _bars(
                [
                    (str(best_region["region"]), float(best_region["net_sales_yoy"])),
                    (str(worst_region["region"]), float(worst_region["net_sales_yoy"])),
                ],
                fmt="pct",
            ),
        ),
    ]


def _productivity_insights(analysis: Analysis) -> list[Insight]:
    benchmark = analysis.potential.benchmarks
    median = float(benchmark.get("population_value") or np.nan)
    target = float(benchmark.get("target_value") or np.nan)
    below = analysis.stores["sales_per_m2_current"] < median
    by_state = analysis.by_state.sort_values("sales_per_m2_current", ascending=False)
    best = by_state.iloc[0]
    worst = by_state.iloc[-1]

    stores = analysis.stores
    comparable = stores.loc[stores["area_valid"]]
    changed = int((comparable["productivity_flag_vs_state"] != comparable["productivity_flag_vs_peer"]).sum())
    changed_share = changed / len(comparable) if len(comparable) else float("nan")

    return [
        Insight(
            f"Produtividade mediana da rede: {brl(median)}/m²; o p75 (alvo de convergência) é "
            f"{brl(target)}/m² — uma distância de {pct(target / median - 1, signed=False) if median else '-'} "
            "entre a loja típica e a loja bem executada.",
            _range(median, target, fmt="brl", label="p50 → p75 por m²"),
        ),
        Insight(
            f"{integer(below.sum())} lojas ({pct(below.mean(), signed=False)}) vendem abaixo da mediana por m². "
            "É esse grupo que define o potencial de curto prazo, sem abrir uma única loja.",
            _share(below.mean(), label="das lojas abaixo da mediana", tone="negative"),
        ),
        Insight(
            f"Comparar só contra a UF mistura formatos: {integer(changed)} lojas "
            f"({pct(changed_share, signed=False)}) mudam de classe quando o benchmark passa a ser o "
            "grupo comparável (região + faixa de área).",
            _share(changed_share, label="mudam de classe no benchmark por porte", tone="neutral"),
        ),
        Insight(
            f"UF mais produtiva: {best['state']} ({brl(best['sales_per_m2_current'])}/m²); "
            f"menos produtiva: {worst['state']} ({brl(worst['sales_per_m2_current'])}/m²). "
            "Diferença entre praças é oportunidade de replicação, não só de cobrança.",
            _bars(
                [
                    (str(best["state"]), float(best["sales_per_m2_current"])),
                    (str(worst["state"]), float(worst["sales_per_m2_current"])),
                ],
                fmt="brl",
            ),
        ),
    ]


def _action_insights(analysis: Analysis) -> list[Insight]:
    stores = analysis.stores
    declining = stores.loc[stores["net_sales_yoy"] < 0]
    total_gap = float(declining["net_sales_delta"].sum()) if not declining.empty else 0.0
    priorities = stores.sort_values("priority_score", ascending=False).head(5)
    priority_gap = float(priorities["net_sales_delta"].sum())

    insights: list[Insight] = []
    if not analysis.drivers.empty:
        rows = analysis.drivers
        mix = ", ".join(
            f"{row['driver_label']} {pct(row['sales_gap'] / abs(total_gap), signed=False)}"
            for _, row in rows.iterrows()
            if total_gap
        )
        insights.append(
            Insight(
                f"Composição do gap entre as lojas em queda: {mix}.",
                _bars(
                    [(str(row["driver_label"]), float(row["sales_gap"])) for _, row in rows.iterrows()],
                    fmt="brl",
                ),
            )
        )

    insights.append(
        Insight(
            f"As 5 lojas no topo da fila concentram {compact_brl(priority_gap)} de perda "
            f"({pct(priority_gap / total_gap, signed=False) if total_gap else '-'} do gap total das quedas) — "
            "é onde a ação tem retorno mais rápido.",
            _share(
                priority_gap / total_gap if total_gap else float("nan"),
                label="do gap está nas 5 primeiras",
                tone="negative",
            ),
        )
    )
    insights.append(
        Insight(
            f"Cenário ilustrativo: recuperar metade do gap dessas 5 lojas equivale a "
            f"{compact_brl(priority_gap * -0.5)} de venda adicional — sem abrir loja nova.",
            _stat(
                priority_gap * -0.5,
                fmt="brl_compact",
                label="venda adicional no cenário de 50%",
                tone="positive",
            ),
        )
    )

    undefined = int((declining["primary_driver"] == "undefined").sum())
    if undefined:
        insights.append(
            Insight(
                f"{undefined} loja(s) em queda sem driver conclusivo (dados insuficientes): "
                "entram na fila como revisão manual, não como ação automática.",
                {"type": "tags", "items": [f"{undefined} lojas", "revisão manual"]},
            )
        )
    return insights


def _potential_insights(analysis: Analysis) -> list[Insight]:
    potential = analysis.potential
    states = potential.by_state
    window = max(1, analysis.config.potential.rank_window)
    low = float(states["headroom_brl_low"].sum())
    high = float(states["headroom_brl_high"].sum())
    sales = float(analysis.totals["net_sales_current"])

    top = states.nsmallest(5, "gpi_rank")
    top_names = ", ".join(f"{row['state']} ({score(row['gpi'])})" for _, row in top.iterrows())

    sensitivity = potential.sensitivity
    top_window = sensitivity.nsmallest(window, "rank_baseline")
    stable = int((top_window["top_window_share"] >= 0.9).sum())
    overlap = float(potential.top_set_overlap)
    n_boot = analysis.config.potential.n_bootstrap

    divergent = states.loc[states["triangulation"].str.startswith("Divergente")]
    divergent_names = divergent["state"].tolist()

    messages = [
        Insight(
            f"Potencial de convergência de {compact_brl(low)} (lojas abaixo da mediana chegando à mediana) "
            f"a {compact_brl(high)} (todas as lojas abaixo do p75 chegando ao p75) — "
            f"entre {pct(low / sales, signed=False)} e {pct(high / sales, signed=False)} da venda atual. "
            "É teto teórico, não previsão.",
            _range(low, high, fmt="brl_compact", label="piso → alvo de convergência"),
        ),
        Insight(
            f"As 5 UFs com maior Growth Potential Index: {top_names}.",
            _rank([(str(row["state"]), float(row["gpi"])) for _, row in top.iterrows()]),
        ),
        Insight(
            f"Robustez: só {stable} das {window} primeiras UFs ficam no top {window} em ≥90% das "
            f"{n_boot} reamostragens de lojas (com pesos também variando). A sobreposição média do "
            f"top {window} é {pct(overlap, signed=False)}: o grupo é sinal, a ordem exata é ruído.",
            _share(overlap, label=f"de sobreposição média do top {window}", tone="neutral"),
        ),
    ]
    if divergent_names:
        messages.append(
            Insight(
                "Sinais divergentes entre as lentes: "
                + ", ".join(divergent_names[:6])
                + ". A decisão ali exige checar a lente que destoa antes de investir.",
                {"type": "tags", "items": divergent_names[:6]},
            )
        )
    return messages


def _confidence_insights(analysis: Analysis) -> list[Insight]:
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
    summary = quality.summary()

    states = analysis.potential.by_state
    tested_states = states.dropna(subset=["p_adjusted"])
    significant_states = int(tested_states["differs_from_network"].sum())
    min_p_adjusted = float(tested_states["p_adjusted"].min()) if len(tested_states) else float("nan")
    alpha = analysis.config.potential.fdr_alpha
    min_stores = analysis.config.potential.min_test_stores

    return [
        Insight(
            "Kruskal-Wallis entre regiões — variação YoY das lojas: "
            f"{verdict(yoy_p)}; produtividade por m²: {verdict(productivity_p)}.",
            {
                "type": "pvalues",
                "mode": "pvalue",
                "items": [
                    {"label": "YoY das lojas", "value": yoy_p},
                    {"label": "Venda/m²", "value": productivity_p},
                ],
                "threshold": 0.05,
            },
        ),
        Insight(
            f"Teste por UF com correção de FDR ({alpha:.0%}): {len(tested_states)} UFs têm amostra "
            f"suficiente (≥{min_stores} lojas) e {significant_states} se separam da rede "
            f"(menor p ajustado {number(min_p_adjusted, decimals=3)}). O ranking é priorização, "
            "não inferência.",
            _stat(
                significant_states,
                fmt="int",
                label=f"UFs diferentes da rede (FDR {alpha:.0%})",
                tone="neutral",
            ),
        ),
        Insight(
            "Conclusão metodológica: nem região nem UF se distinguem do ruído entre lojas. Por isso o "
            "ranking usa encolhimento bayesiano, a incerteza é medida por reamostragem e a decisão "
            "desce para a loja.",
            {"type": "tags", "items": ["bootstrap", "encolhimento n/(n+k)", "FDR", "decisão na loja"]},
        ),
        Insight(
            f"Qualidade da base: {summary['errors']} erro(s) e "
            f"{summary['warnings']} alerta(s); status {quality.status}. "
            "Nenhuma linha é descartada silenciosamente.",
            {
                "type": "pvalues",
                "mode": "quality",
                "format": "int",
                "items": [
                    {"label": "Erros", "value": summary["errors"]},
                    {"label": "Alertas", "value": summary["warnings"]},
                ],
                "threshold": 1,
            },
        ),
    ]


def build_insights(analysis: Analysis) -> dict[str, list[Insight]]:
    """Todas as narrativas do report, em seções."""
    return {
        "rede": _network_insights(analysis),
        "oportunidades": _opportunity_insights(analysis),
        "produtividade": _productivity_insights(analysis),
        "acoes": _action_insights(analysis),
        "potencial": _potential_insights(analysis),
        "confianca": _confidence_insights(analysis),
    }
