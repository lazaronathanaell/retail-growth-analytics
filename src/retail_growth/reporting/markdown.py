"""Relatório executivo em Markdown (versionável, revisável em PR).

Este arquivo é gerado, mas é lido como documento: foi escrito para ser o
primeiro contato de quem abre o repositório no GitHub.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from retail_growth.pipeline import Analysis
from retail_growth.reporting.format import brl, compact_brl, integer, number, pct, score


def _table(headers: list[str], rows: list[list[str]]) -> str:
    head = "| " + " | ".join(headers) + " |"
    separator = "| " + " | ".join(["---"] * len(headers)) + " |"
    body = "\n".join("| " + " | ".join(str(cell) for cell in row) + " |" for row in rows)
    return f"{head}\n{separator}\n{body}"


def _kpi_rows(analysis: Analysis) -> list[list[str]]:
    totals = analysis.totals
    return [
        ["Lojas", integer(totals["stores"]), "-", "-"],
        ["Vendas (Act)", brl(totals["net_sales_current"]), "-", "-"],
        ["Vendas (LY)", brl(totals["net_sales_previous"]), "-", "-"],
        ["Variação YoY", compact_brl(totals["net_sales_delta"]), pct(totals["net_sales_yoy"]), "-"],
        ["Fluxo", integer(totals["footfall_current"]), pct(totals["footfall_yoy"]), "pessoas"],
        [
            "Conversão",
            f"{pct(totals['conversion_current'], signed=False)}",
            pct(totals["conversion_yoy"]),
            "tickets/fluxo",
        ],
        ["Ticket médio", brl(totals["avg_ticket_current"]), pct(totals["avg_ticket_yoy"]), "R$"],
        ["Venda/m²", brl(totals["sales_per_m2_current"]), pct(totals["sales_per_m2_yoy"]), "R$/m²"],
    ]


def _store_rows(frame: pd.DataFrame, limit: int) -> list[list[str]]:
    rows = []
    for _, row in frame.head(limit).iterrows():
        rows.append(
            [
                str(row["store_id"]),
                f"{row['region']}/{row['state']}",
                brl(row["net_sales_current"]),
                compact_brl(row["net_sales_delta"]),
                pct(row["net_sales_yoy"]),
            ]
        )
    return rows


def write_executive_report(
    analysis: Analysis,
    insights: dict[str, list[str]],
    path: Path,
    *,
    source_label: str,
) -> Path:
    """Escreve o relatório executivo completo."""
    path.parent.mkdir(parents=True, exist_ok=True)
    totals = analysis.totals
    potential = analysis.potential
    states = potential.by_state
    regions = potential.by_region
    top_n = analysis.config.report.top_n

    lines: list[str] = []
    add = lines.append

    add("# Relatório executivo — performance e potencial de crescimento")
    add("")
    add(
        f"> Base: `{source_label}` · {integer(totals['stores'])} lojas · "
        f"{int(analysis.by_state['state'].nunique())} UFs · "
        f"fingerprint da configuração `{analysis.config.fingerprint()}`."
    )
    add("")
    add(
        "> **Dataset anonimizado**: identificadores são pseudônimos e os valores foram "
        "perturbados de forma calibrada. A estrutura estatística foi validada — ver "
        "[`docs/dados.md`](../docs/dados.md)."
    )
    add("")

    add("## 1. Sumário executivo")
    add("")
    for section, title in (
        ("rede", "Panorama da rede"),
        ("oportunidades", "Oportunidades e riscos"),
        ("produtividade", "Produtividade do espaço"),
        ("potencial", "Potencial de crescimento"),
        ("confianca", "Confiança da análise"),
    ):
        add(f"**{title}**")
        add("")
        for message in insights.get(section, []):
            add(f"- {message.text}")
        add("")

    add("## 2. KPIs da rede")
    add("")
    add(_table(["Indicador", "Valor", "Variação YoY", "Unidade"], _kpi_rows(analysis)))
    add("")

    add("## 3. Pergunta 1 — Onde estão as oportunidades e os riscos?")
    add("")
    add(f"Ranking por variação absoluta de vendas (top {top_n}).")
    add("")
    add("### Maiores crescimentos")
    add("")
    add(
        _table(
            ["Loja", "Região/UF", "Vendas Act", "Δ YoY", "YoY %"],
            _store_rows(analysis.stores.sort_values("net_sales_delta", ascending=False), top_n),
        )
    )
    add("")
    add("### Maiores quedas")
    add("")
    add(
        _table(
            ["Loja", "Região/UF", "Vendas Act", "Δ YoY", "YoY %"],
            _store_rows(analysis.stores.sort_values("net_sales_delta", ascending=True), top_n),
        )
    )
    add("")

    add("### Recorte por região")
    add("")
    region_rows = [
        [
            str(row["region"]),
            integer(row["stores"]),
            brl(row["net_sales_current"]),
            compact_brl(row["net_sales_delta"]),
            pct(row["net_sales_yoy"]),
            pct(row["footfall_yoy"]),
            pct(row["conversion_yoy"]),
            pct(row["avg_ticket_yoy"]),
        ]
        for _, row in regions.iterrows()
    ]
    add(
        _table(
            ["Região", "Lojas", "Vendas Act", "Δ R$", "YoY", "Fluxo", "Conversão", "Ticket"],
            region_rows,
        )
    )
    add("")

    add("## 4. Pergunta 2 — A rede está produtiva?")
    add("")
    benchmarks = potential.benchmarks
    add(
        f"Benchmarks de venda/m²: mediana **{brl(benchmarks['population_value'])}**, "
        f"p75 **{brl(benchmarks['target_value'])}** "
        f"(n = {integer(benchmarks['n_stores'])} lojas com área válida)."
    )
    add("")
    state_productivity = analysis.by_state.sort_values("sales_per_m2_current", ascending=False)
    add(
        _table(
            ["UF", "Lojas", "Venda/m²", "vs mediana da rede", "Classificação"],
            [
                [
                    str(row["state"]),
                    integer(row["stores"]),
                    brl(row["sales_per_m2_current"]),
                    pct(row["sales_per_m2_vs_national"]),
                    str(
                        {
                            "super": "Superperforming",
                            "sub": "Subperforming",
                            "neutral": "Neutro",
                            "na": "Sem dado",
                        }.get(row.get("productivity_flag_vs_national"), "Neutro")
                    ),
                ]
                for _, row in state_productivity.iterrows()
            ],
        )
    )
    add("")

    add("## 5. Pergunta 3 — O que fazer primeiro?")
    add("")
    add(
        "Prioridade = perda em R$ ajustada pelo fluxo atual (lojas de alto fluxo revertem "
        "mais rápido). O driver indica a alavanca que mais puxou a queda."
    )
    add("")
    priorities = analysis.stores.sort_values("priority_score", ascending=False).head(top_n)
    add(
        _table(
            ["Loja", "Região/UF", "Δ R$", "YoY", "Fluxo", "Driver", "Ação recomendada"],
            [
                [
                    str(row["store_id"]),
                    f"{row['region']}/{row['state']}",
                    compact_brl(row["net_sales_delta"]),
                    pct(row["net_sales_yoy"]),
                    integer(row["footfall_current"]),
                    str(row["driver_label"]),
                    str(row["recommended_action"]),
                ]
                for _, row in priorities.iterrows()
            ],
        )
    )
    add("")

    if not analysis.drivers.empty:
        add("### Gap por driver (lojas em queda)")
        add("")
        add(
            _table(
                ["Driver", "Lojas", "Gap total (R$)", "Gap médio por loja"],
                [
                    [
                        str(row["driver_label"]),
                        integer(row["stores"]),
                        brl(row["sales_gap"]),
                        brl(row["gap_per_store"]),
                    ]
                    for _, row in analysis.drivers.iterrows()
                ],
            )
        )
        add("")

    add("## 6. Triangulação do potencial de crescimento")
    add("")
    add(
        "Três lentes independentes por UF — **momento** (YoY encolhido por tamanho de amostra), "
        "**folga de produtividade** (convergência ao p75) e **risco** (dispersão, concentração "
        "e peso das lojas em queda) — normalizadas em percentil e combinadas no Growth Potential "
        "Index (GPI)."
    )
    add("")
    add(
        _table(
            [
                "UF",
                "Região",
                "Lojas",
                "YoY",
                "YoY ajustado",
                "Potencial (p75)",
                "GPI",
                "Quadrante",
                "Triangulação",
                "p ajustado",
            ],
            [
                [
                    str(row["state"]),
                    str(row["region"]),
                    integer(row["stores"]),
                    pct(row["net_sales_yoy"]),
                    pct(row["shrunk_yoy"]),
                    compact_brl(row["headroom_brl_high"]),
                    score(row["gpi"]),
                    str(row["quadrant_label"]),
                    str(row["triangulation"]),
                    number(row.get("p_adjusted"), decimals=3) if pd.notna(row.get("p_adjusted")) else "—",
                ]
                for _, row in states.iterrows()
            ],
        )
    )
    add("")
    add(
        "> O `p ajustado` vem do teste de cada UF contra a rede (bootstrap de lojas) com "
        "correção de FDR (Benjamini-Hochberg). UFs com menos de "
        f"{analysis.config.potential.min_test_stores} lojas não são testadas."
    )
    add("")

    add("### Recorte por região")
    add("")
    add(
        _table(
            ["Região", "YoY", "Potencial piso", "Potencial alvo", "GPI", "Quadrante", "UFs destaque"],
            [
                [
                    str(row["region"]),
                    pct(row["net_sales_yoy"]),
                    compact_brl(row["potential_brl_low"]),
                    compact_brl(row["potential_brl_high"]),
                    score(row["gpi"]),
                    str(row["quadrant_label"]),
                    str(row.get("top_states") or "-"),
                ]
                for _, row in regions.iterrows()
            ],
        )
    )
    add("")

    add("### Análise de sensibilidade")
    add("")
    sensitivity = states.nsmallest(10, "gpi_rank")
    add(
        _table(
            [
                "UF",
                "Rank base",
                "Pesos iguais",
                "Foco momento",
                "Foco folga",
                "Entropia",
                "Rank bootstrap (p10-p90)",
                "No top 10",
            ],
            [
                [
                    str(row["state"]),
                    integer(row["rank_baseline"]),
                    integer(row["rank_equal"]),
                    integer(row["rank_momentum_heavy"]),
                    integer(row["rank_headroom_heavy"]),
                    integer(row["rank_entropy"]),
                    f"{integer(row['rank_mc_p10'])}-{integer(row['rank_mc_p90'])}",
                    pct(row["top_window_share"], signed=False),
                ]
                for _, row in sensitivity.iterrows()
            ],
        )
    )
    add("")

    add("### Testes estatísticos")
    add("")
    tests = potential.tests
    yoy_test = tests.get("yoy_by_region", {})
    productivity_test = tests.get("productivity_by_region", {})
    tested = states.dropna(subset=["p_adjusted"])
    add(
        _table(
            ["Teste (Kruskal-Wallis entre regiões)", "Estatística H", "p-valor", "Leitura"],
            [
                [
                    "Variação YoY das lojas",
                    f"{yoy_test.get('statistic', float('nan')):.2f}".replace(".", ","),
                    f"p = {number(yoy_test.get('pvalue'), decimals=3)}",
                    "diferenças regionais não se distinguem do ruído"
                    if yoy_test.get("pvalue", 1) >= 0.05
                    else "há diferença regional relevante",
                ],
                [
                    "Produtividade (venda/m²)",
                    f"{productivity_test.get('statistic', float('nan')):.2f}".replace(".", ","),
                    f"p = {number(productivity_test.get('pvalue'), decimals=3)}",
                    "benchmark regional é estável"
                    if productivity_test.get("pvalue", 1) >= 0.05
                    else "benchmark regional difere entre praças",
                ],
                [
                    f"UF vs rede (FDR {analysis.config.potential.fdr_alpha:.0%})",
                    "—",
                    f"menor p ajustado {number(tested['p_adjusted'].min(), decimals=3)}",
                    f"{integer(int(tested['differs_from_network'].sum()))} de "
                    f"{integer(len(tested))} UFs testadas diferem da rede",
                ],
            ],
        )
    )
    add("")

    add("## 7. Qualidade dos dados")
    add("")
    add(
        _table(
            ["Verificação", "Severidade", "Ocorrências", "Detalhe"],
            [
                [str(row["check"]), str(row["severity"]), integer(row["count"]), str(row["detail"])]
                for _, row in analysis.quality.to_frame().iterrows()
            ],
        )
    )
    add("")

    add("## 8. Método e parâmetros")
    add("")
    add(
        "- Decomposição exata: `vendas = fluxo × conversão × ticket médio`, avaliada em log "
        "(`ln(vendas Act/LY) = ln(fluxo) + ln(conversão) + ln(ticket)`); o driver é a maior "
        "contribuição negativa."
    )
    add(
        "- Produtividade: `venda/m² = vendas / área`; área `<= "
        f"{analysis.config.data.min_area_m2:g} m²` é tratada como ausente."
    )
    add(
        f"- Classificação super/sub: desvio de ±{analysis.config.productivity.threshold_pct:.0%} "
        "em relação à mediana da UF."
    )
    add(
        f"- GPI: pesos momento {analysis.config.potential.weight_momentum:.2f}, "
        f"folga {analysis.config.potential.weight_headroom:.2f}, "
        f"risco {analysis.config.potential.weight_risk:.2f}; "
        f"encolhimento k = {analysis.config.potential.shrinkage_k:g}."
    )
    add(
        f"- Sensibilidade: {analysis.config.potential.n_simulations} sorteios Dirichlet "
        f"(seed {analysis.config.potential.seed}) + pesos alternativos e por entropia."
    )
    add("")
    add("Detalhamento completo em [`docs/metodologia.md`](../docs/metodologia.md).")
    add("")

    add("## 9. Como reproduzir")
    add("")
    add("```bash")
    add("make install          # cria .venv e instala o pacote + dependências de dev")
    add("make data             # gera data/retail_stores.csv (anonimizado) a partir de data/raw/")
    add("make run              # pipeline completo -> build/report/")
    add("make test             # suíte de testes")
    add("```")
    add("")

    path.write_text("\n".join(lines), encoding="utf-8")
    return path
