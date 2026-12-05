"""Exportação para Excel com formatação de apresentação.

Um analista de negócio vai abrir este arquivo antes de ler o README. Por isso
ele sai com cabeçalho congelado, filtros, larguras ajustadas e formatos
numéricos pt-BR — não é um ``to_excel`` cru.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.dimensions import ColumnDimension

from retail_growth.config import AnalysisConfig
from retail_growth.pipeline import Analysis
from retail_growth.schema import COLUMNS

_HEADER_FILL = PatternFill("solid", fgColor="211C16")
_HEADER_FONT = Font(color="F5F0E7", bold=True, size=10)
_BORDER = Border(bottom=Side(style="thin", color="E2D7C5"))
_TITLE_FONT = Font(bold=True, size=10, color="6B6154")

_PERCENT_SUFFIXES = ("_yoy", "_share", "_pct")
_PERCENT_PREFIXES = ("conversion_", "potential_pct", "headroom_pct")
_SCORE_COLUMNS = {"gpi", "momentum_score", "headroom_score", "risk_score", "top_window_share"}
_MONEY_PREFIXES = (
    "net_sales_",
    "avg_ticket_",
    "sales_per_m2_",
    "headroom_brl_",
    "potential_brl_",
    "priority_score",
)
_COUNT_PREFIXES = ("footfall_", "transactions_")


def _number_format(column: str) -> str | None:
    if column.endswith(_PERCENT_SUFFIXES) or column.startswith(_PERCENT_PREFIXES):
        return "0.0%"
    if column in _SCORE_COLUMNS:
        return "0.0"
    if column.startswith("rank_") or column == "gpi_rank":
        return "0"
    if column.startswith(_MONEY_PREFIXES):
        return "#,##0"
    if column.startswith(_COUNT_PREFIXES) or column in {"stores", "state_count", "stores_below_base"}:
        return "#,##0"
    if column == "area_m2":
        return "#,##0.0"
    return None


def _style_sheet(worksheet: Any) -> None:
    """Aplica cabeçalho, congelamento, filtro, largura e formatos."""
    worksheet.freeze_panes = "A2"
    worksheet.row_dimensions[1].height = 22

    for cell in worksheet[1]:
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(vertical="center", horizontal="left", wrap_text=False)

    if worksheet.max_row > 1 and worksheet.max_column > 0:
        worksheet.auto_filter.ref = worksheet.dimensions

    headers = [cell.value for cell in worksheet[1]]
    for index, header in enumerate(headers, start=1):
        letter = get_column_letter(index)
        width = len(str(header)) + 4
        for cell in worksheet[letter][1:]:
            if cell.value is None:
                continue
            formatted = f"{cell.value}" if not isinstance(cell.value, float) else f"{cell.value:,.2f}"
            width = max(width, min(len(formatted) + 2, 42))
        worksheet.column_dimensions[letter] = ColumnDimension(worksheet, letter, width=width)

        number_format = _number_format(str(header))
        if number_format:
            for cell in worksheet[letter][1:]:
                cell.number_format = number_format

        for cell in worksheet[letter][1:]:
            cell.border = _BORDER


def _add_color_scale(worksheet: Any, column_name: str = "net_sales_yoy") -> None:
    headers = [cell.value for cell in worksheet[1]]
    if column_name not in headers:
        return
    index = headers.index(column_name) + 1
    letter = get_column_letter(index)
    last_row = max(2, worksheet.max_row)
    worksheet.conditional_formatting.add(
        f"{letter}2:{letter}{last_row}",
        ColorScaleRule(
            start_type="min",
            start_color="AD4630",
            mid_type="num",
            mid_value=0,
            mid_color="F5F0E7",
            end_type="max",
            end_color="1E6B63",
        ),
    )


def _resumo_frame(analysis: Analysis) -> pd.DataFrame:
    totals = analysis.totals
    quality = analysis.quality.summary()
    potential = analysis.potential
    sales = float(totals["net_sales_current"])
    potential_high = float(potential.by_state["headroom_brl_high"].sum())

    rows: list[tuple[str, Any, str]] = [
        ("Lojas analisadas", totals["stores"], "un"),
        ("UFs cobertas", int(analysis.by_state["state"].nunique()), "un"),
        ("Vendas período atual", totals["net_sales_current"], "R$"),
        ("Vendas ano anterior", totals["net_sales_previous"], "R$"),
        ("Variação YoY (R$)", totals["net_sales_delta"], "R$"),
        ("Variação YoY (%)", totals["net_sales_yoy"], "%"),
        ("Fluxo atual", totals["footfall_current"], "pessoas"),
        ("Variação de fluxo (%)", totals["footfall_yoy"], "%"),
        ("Conversão atual", totals["conversion_current"], "%"),
        ("Variação de conversão (%)", totals["conversion_yoy"], "%"),
        ("Ticket médio atual", totals["avg_ticket_current"], "R$"),
        ("Variação de ticket médio (%)", totals["avg_ticket_yoy"], "%"),
        ("Venda por m²", totals["sales_per_m2_current"], "R$/m²"),
        ("Variação de venda/m² (%)", totals["sales_per_m2_yoy"], "%"),
        ("Potencial de convergência (piso)", float(potential.by_state["headroom_brl_low"].sum()), "R$"),
        ("Potencial de convergência (alvo)", potential_high, "R$"),
        ("Potencial como % da venda", potential_high / sales if sales else float("nan"), "%"),
        ("Status de qualidade", quality["status"], "-"),
        ("Erros de qualidade", quality["errors"], "un"),
        ("Alertas de qualidade", quality["warnings"], "un"),
    ]
    return pd.DataFrame(rows, columns=["Indicador", "Valor", "Unidade"])


def _params_frame(config: AnalysisConfig) -> pd.DataFrame:
    rows = [
        ("min_area_m2", config.data.min_area_m2),
        ("threshold_pct (produtividade)", config.productivity.threshold_pct),
        ("top_n (prioridades)", config.priority.top_n),
        ("traffic_weight", config.priority.traffic_weight),
        ("benchmark_base", config.potential.benchmark_base),
        ("benchmark_target", config.potential.benchmark_target),
        ("weight_momentum", config.potential.weight_momentum),
        ("weight_headroom", config.potential.weight_headroom),
        ("weight_risk", config.potential.weight_risk),
        ("n_simulations", config.potential.n_simulations),
        ("seed", config.potential.seed),
        ("rank_window", config.potential.rank_window),
        ("shrinkage_k", config.potential.shrinkage_k),
        ("config_fingerprint", config.fingerprint()),
    ]
    return pd.DataFrame(rows, columns=["Parâmetro", "Valor"])


def _dictionary_frame() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "coluna": spec.name,
                "rótulo": spec.label,
                "unidade": spec.unit,
                "tipo": spec.kind,
                "descrição": spec.description,
            }
            for spec in COLUMNS
        ]
    )


def write_workbook(analysis: Analysis, path: Path) -> Path:
    """Gera o workbook completo com uma aba por pergunta de negócio."""
    path.parent.mkdir(parents=True, exist_ok=True)

    priorities = analysis.stores.sort_values("priority_score", ascending=False).head(
        analysis.config.priority.top_n
    )
    sheet_frames: list[tuple[str, pd.DataFrame]] = [
        ("Resumo", _resumo_frame(analysis)),
        ("Base_Lojas", analysis.stores),
        ("Resumo_UF", analysis.by_state),
        ("Resumo_Regiao", analysis.by_region),
        ("Potencial_UF", analysis.potential.by_state),
        ("Sensibilidade", analysis.potential.sensitivity),
        ("Prioridades", priorities),
        (
            "Top_Oportunidades",
            analysis.stores.sort_values("net_sales_delta", ascending=False).head(
                analysis.config.report.top_n
            ),
        ),
        (
            "Top_Riscos",
            analysis.stores.sort_values("net_sales_delta", ascending=True).head(analysis.config.report.top_n),
        ),
        ("Qualidade", analysis.quality.to_frame()),
        ("Parametros", _params_frame(analysis.config)),
        ("Dicionario_Dados", _dictionary_frame()),
    ]

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, frame in sheet_frames:
            frame.to_excel(writer, sheet_name=name[:31], index=False)
        workbook = writer.book
        for name, _ in sheet_frames:
            _style_sheet(workbook[name[:31]])
            _add_color_scale(workbook[name[:31]])

        # A aba de resumo é mais legível com a coluna A larga e valores alinhados.
        resumo = workbook["Resumo"]
        resumo.column_dimensions["A"].width = 38
        resumo.column_dimensions["B"].width = 22
        for row in resumo.iter_rows(min_row=2):
            label, value = row[0], row[1]
            label.font = _TITLE_FONT
            if isinstance(value.value, (int, float)):
                value.number_format = "#,##0.00"

    return path
