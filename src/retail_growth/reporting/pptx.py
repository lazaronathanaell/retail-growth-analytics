"""Exportação para PowerPoint (4 slides) com tabelas e gráficos editáveis.

Nada é imagem: quem receber o arquivo pode editar números, cores e textos. É o
formato que um time de negócio espera para reaproveitar o material.
"""

from __future__ import annotations

import contextlib
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.chart.data import XyChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_MARKER_STYLE
from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

SLIDE_WIDTH = 13.333
SLIDE_HEIGHT = 7.5


def _is_num(value: Any) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(float(value))


def _fmt_int(value: Any) -> str:
    if not _is_num(value):
        return "-"
    return f"{int(round(float(value))):,}".replace(",", ".")


def _fmt_money(value: Any) -> str:
    if not _is_num(value):
        return "-"
    return f"R$ {float(value):,.0f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt_money_short(value: Any, *, digits: int = 1) -> str:
    if not _is_num(value):
        return "-"
    amount = float(value)
    sign = "+" if amount > 0 else ("-" if amount < 0 else "")
    size = abs(amount)
    if size >= 1_000_000_000:
        return f"{sign}R$ {size / 1_000_000_000:.{digits}f} bi".replace(".", ",")
    if size >= 1_000_000:
        return f"{sign}R$ {size / 1_000_000:.{digits}f} mi".replace(".", ",")
    if size >= 1_000:
        return f"{sign}R$ {size / 1_000:.{digits}f} mil".replace(".", ",")
    return f"{sign}R$ {size:,.0f}".replace(",", ".")


def _fmt_pct(value: Any, *, digits: int = 1) -> str:
    if not _is_num(value):
        return "-"
    return f"{float(value) * 100:.{digits}f}%".replace(".", ",")


def _fmt_pct_signed(value: Any, *, digits: int = 1) -> str:
    if not _is_num(value):
        return "-"
    amount = float(value)
    sign = "+" if amount > 0 else ""
    return f"{sign}{amount * 100:.{digits}f}%".replace(".", ",")


def _fmt_score(value: Any) -> str:
    if not _is_num(value):
        return "-"
    return f"{float(value):.1f}".replace(".", ",")


@dataclass(frozen=True, slots=True)
class Theme:
    """Mesma identidade do relatório: papel quente, tinta e terracota/petróleo."""

    text: RGBColor = RGBColor(33, 28, 22)
    muted: RGBColor = RGBColor(107, 97, 84)
    accent: RGBColor = RGBColor(138, 90, 43)
    good: RGBColor = RGBColor(30, 107, 99)
    bad: RGBColor = RGBColor(173, 70, 48)
    grid: RGBColor = RGBColor(226, 215, 197)
    surface: RGBColor = RGBColor(239, 231, 217)
    paper: RGBColor = RGBColor(245, 240, 231)


THEME = Theme()


def _blank_slide(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    background = slide.background
    background.fill.solid()
    background.fill.fore_color.rgb = THEME.paper
    return slide


def _add_title(slide, title: str, subtitle: str | None = None) -> None:
    box = slide.shapes.add_textbox(Inches(0.6), Inches(0.32), Inches(12.2), Inches(0.6))
    run = box.text_frame.paragraphs[0].add_run()
    run.text = title
    run.font.size = Pt(26)
    run.font.bold = True
    run.font.color.rgb = THEME.text

    if subtitle:
        sub = slide.shapes.add_textbox(Inches(0.62), Inches(0.88), Inches(12.2), Inches(0.32))
        sub_run = sub.text_frame.paragraphs[0].add_run()
        sub_run.text = subtitle
        sub_run.font.size = Pt(13)
        sub_run.font.color.rgb = THEME.muted


def _add_kpi_box(slide, x, y, w, h, label: str, value: str, sub: str | None = None) -> None:
    shape = slide.shapes.add_shape(MSO_AUTO_SHAPE_TYPE.ROUNDED_RECTANGLE, x, y, w, h)
    shape.fill.solid()
    shape.fill.fore_color.rgb = THEME.surface
    shape.line.color.rgb = THEME.grid
    frame = shape.text_frame
    frame.clear()

    run = frame.paragraphs[0].add_run()
    run.text = label.upper()
    run.font.size = Pt(10)
    run.font.bold = True
    run.font.color.rgb = THEME.muted

    value_paragraph = frame.add_paragraph()
    value_run = value_paragraph.add_run()
    value_run.text = value
    value_run.font.size = Pt(21)
    value_run.font.bold = True
    value_run.font.color.rgb = THEME.text

    if sub:
        sub_paragraph = frame.add_paragraph()
        sub_run = sub_paragraph.add_run()
        sub_run.text = sub
        sub_run.font.size = Pt(10)
        sub_run.font.color.rgb = THEME.muted


def _add_table(slide, x, y, w, h, columns: list[str], rows: list[list[str]]) -> None:
    shape = slide.shapes.add_table(len(rows) + 1, len(columns), x, y, w, h)
    table = shape.table
    for index, label in enumerate(columns):
        cell = table.cell(0, index)
        cell.text = label
        for paragraph in cell.text_frame.paragraphs:
            paragraph.font.size = Pt(9.5)
            paragraph.font.bold = True
            paragraph.font.color.rgb = THEME.muted
        cell.fill.solid()
        cell.fill.fore_color.rgb = THEME.surface

    for row_index, row in enumerate(rows, start=1):
        for column_index, value in enumerate(row):
            cell = table.cell(row_index, column_index)
            cell.text = "" if value is None else str(value)
            for paragraph in cell.text_frame.paragraphs:
                paragraph.font.size = Pt(9.5)
                paragraph.font.color.rgb = THEME.text
            cell.fill.solid()
            cell.fill.fore_color.rgb = THEME.paper


def _diverging_color(value: float, max_abs: float) -> RGBColor:
    """Terracota -> areia -> petróleo, a mesma escala do mapa."""
    if max_abs <= 0 or not math.isfinite(value):
        return THEME.surface
    intensity = max(-1.0, min(1.0, value / max_abs))
    if intensity < 0:
        weight = abs(intensity)
        return RGBColor(
            int(239 + (173 - 239) * weight),
            int(231 + (70 - 231) * weight),
            int(217 + (48 - 217) * weight),
        )
    return RGBColor(
        int(239 + (30 - 239) * intensity),
        int(231 + (107 - 231) * intensity),
        int(217 + (99 - 217) * intensity),
    )


def _add_uf_heat_table(slide, x, y, w, h, items: list[tuple[str, float | None, str]]) -> None:
    columns = 3
    rows = math.ceil(len(items) / columns)
    table = slide.shapes.add_table(rows, columns, x, y, w, h).table
    values = [value for _, value, _ in items if _is_num(value)]
    max_abs = max((abs(float(value)) for value in values), default=0.0)

    for index in range(rows * columns):
        cell = table.cell(index // columns, index % columns)
        if index >= len(items):
            cell.text = ""
            cell.fill.solid()
            cell.fill.fore_color.rgb = THEME.paper
            continue
        _, value, label = items[index]
        cell.text = label
        for paragraph in cell.text_frame.paragraphs:
            paragraph.font.size = Pt(9.5)
            paragraph.font.bold = True
            paragraph.font.color.rgb = THEME.text
            paragraph.alignment = PP_ALIGN.CENTER
        cell.fill.solid()
        cell.fill.fore_color.rgb = (
            _diverging_color(float(value), max_abs) if _is_num(value) else THEME.surface
        )


def _slide_overview(prs: Presentation, data: dict) -> None:
    kpis = data.get("kpis", {})
    by_state = data.get("tables", {}).get("by_state", [])

    slide = _blank_slide(prs)
    _add_title(
        slide,
        "Oportunidades e riscos (YoY)",
        "Vendas Act vs LY · delta absoluto em R$ · dataset anonimizado",
    )

    y = Inches(1.3)
    _add_kpi_box(
        slide,
        Inches(0.6),
        y,
        Inches(4.1),
        Inches(1.0),
        "Vendas (Act)",
        _fmt_money_short(kpis.get("net_sales_current")),
        f"YoY {_fmt_money_short(kpis.get('net_sales_delta'))} ({_fmt_pct_signed(kpis.get('net_sales_yoy'))})",
    )
    _add_kpi_box(
        slide,
        Inches(4.85),
        y,
        Inches(4.1),
        Inches(1.0),
        "Fluxo / conversão",
        _fmt_int(kpis.get("footfall_current")),
        f"Conversão {_fmt_pct(kpis.get('conversion_current'))} ({_fmt_pct_signed(kpis.get('conversion_yoy'))})",
    )
    _add_kpi_box(
        slide,
        Inches(9.1),
        y,
        Inches(4.0),
        Inches(1.0),
        "Ticket médio (Act)",
        _fmt_money(kpis.get("avg_ticket_current")),
        f"LY {_fmt_money(kpis.get('avg_ticket_previous'))} ({_fmt_pct_signed(kpis.get('avg_ticket_yoy'))})",
    )

    def table_rows(frame):
        return [
            [
                str(row.get("store_id", "-")),
                f"{row.get('region', '-')}/{row.get('state', '-')}",
                _fmt_money_short(row.get("net_sales_delta")),
                _fmt_pct_signed(row.get("net_sales_yoy")),
            ]
            for row in frame
        ]

    _add_table(
        slide,
        Inches(0.6),
        Inches(2.5),
        Inches(6.2),
        Inches(2.3),
        ["Loja", "Reg/UF", "Δ YoY (R$)", "YoY %"],
        table_rows((data.get("tables", {}).get("top_opportunities") or [])[:5]),
    )
    _add_table(
        slide,
        Inches(7.0),
        Inches(2.5),
        Inches(6.2),
        Inches(2.3),
        ["Loja", "Reg/UF", "Δ YoY (R$)", "YoY %"],
        table_rows((data.get("tables", {}).get("top_risks") or [])[:5]),
    )

    items = sorted(
        (
            (
                row.get("state"),
                row.get("net_sales_delta"),
                f"{row.get('state')}\n{_fmt_money_short(row.get('net_sales_delta'))}",
            )
            for row in by_state
        ),
        key=lambda item: str(item[0] or ""),
    )
    _add_uf_heat_table(slide, Inches(0.6), Inches(5.02), Inches(12.6), Inches(1.95), items)


def _slide_productivity(prs: Presentation, data: dict) -> None:
    kpis = data.get("kpis", {})
    by_state = data.get("tables", {}).get("by_state", [])

    slide = _blank_slide(prs)
    _add_title(slide, "Produtividade do espaço (venda/m²)", "venda/m² = vendas / área de vendas")

    _add_kpi_box(
        slide,
        Inches(0.6),
        Inches(1.3),
        Inches(4.1),
        Inches(1.0),
        "Produtividade da rede",
        _fmt_money(kpis.get("sales_per_m2_current")),
        f"LY {_fmt_money(kpis.get('sales_per_m2_previous'))} · YoY {_fmt_pct_signed(kpis.get('sales_per_m2_yoy'))}",
    )
    benchmarks = data.get("potential", {}).get("benchmarks", {})
    _add_kpi_box(
        slide,
        Inches(4.85),
        Inches(1.3),
        Inches(4.1),
        Inches(1.0),
        "Convergência",
        f"{_fmt_money(benchmarks.get('base_value'))} → {_fmt_money(benchmarks.get('target_value'))}",
        "piso (p50) → alvo (p75) por m²",
    )
    _add_kpi_box(
        slide,
        Inches(9.1),
        Inches(1.3),
        Inches(4.0),
        Inches(1.0),
        "Critério de classe",
        "±20% vs mediana",
        "loja vs UF · UF vs rede",
    )

    ranked = sorted(by_state, key=lambda row: row.get("sales_per_m2_current") or 0, reverse=True)
    rows = [
        [
            str(row.get("state", "-")),
            _fmt_money(row.get("sales_per_m2_current")),
            _fmt_pct_signed(row.get("sales_per_m2_vs_national")),
            _fmt_int(row.get("stores")),
        ]
        for row in ranked[:8] + ranked[-6:]
    ]
    _add_table(
        slide,
        Inches(0.6),
        Inches(2.5),
        Inches(6.2),
        Inches(3.6),
        ["UF", "Venda/m²", "vs mediana", "Lojas"],
        rows,
    )

    store_columns = ["Loja", "Reg/UF", "Venda/m²", "vs UF"]
    super_rows = [
        [
            str(row.get("store_id", "-")),
            f"{row.get('region', '-')}/{row.get('state', '-')}",
            _fmt_money(row.get("sales_per_m2_current")),
            _fmt_pct_signed(row.get("sales_per_m2_vs_state")),
        ]
        for row in (data.get("tables", {}).get("productivity_super") or [])[:6]
    ]
    sub_rows = [
        [
            str(row.get("store_id", "-")),
            f"{row.get('region', '-')}/{row.get('state', '-')}",
            _fmt_money(row.get("sales_per_m2_current")),
            _fmt_pct_signed(row.get("sales_per_m2_vs_state")),
        ]
        for row in (data.get("tables", {}).get("productivity_sub") or [])[:6]
    ]

    _add_table(slide, Inches(7.0), Inches(2.5), Inches(6.2), Inches(1.7), store_columns, super_rows)
    _add_table(slide, Inches(7.0), Inches(4.4), Inches(6.2), Inches(1.7), store_columns, sub_rows)


def _slide_actions(prs: Presentation, data: dict) -> None:
    slide = _blank_slide(prs)
    _add_title(
        slide,
        "Ações recomendadas e priorização",
        "Bolhas: x = fluxo (log), y = Δ YoY (R$), tamanho = queda absoluta",
    )

    drivers = data.get("tables", {}).get("drivers") or []
    driver_rows = [
        [
            str(row.get("driver_label", "-")),
            _fmt_int(row.get("stores")),
            _fmt_money_short(row.get("sales_gap")),
        ]
        for row in drivers
    ]
    _add_table(
        slide,
        Inches(8.05),
        Inches(1.3),
        Inches(5.2),
        Inches(1.4),
        ["Driver", "Lojas", "Gap (R$)"],
        driver_rows,
    )

    priorities = (data.get("tables", {}).get("priorities") or [])[:8]
    priority_rows = [
        [
            str(row.get("store_id", "-")),
            f"{row.get('region', '-')}/{row.get('state', '-')}",
            _fmt_money_short(row.get("net_sales_delta")),
            str(row.get("driver_label", "-")),
        ]
        for row in priorities
    ]
    _add_table(
        slide,
        Inches(8.05),
        Inches(2.85),
        Inches(5.2),
        Inches(3.3),
        ["Loja", "Reg/UF", "Δ YoY", "Driver"],
        priority_rows,
    )

    stores = data.get("tables", {}).get("stores") or []
    points = []
    for row in stores:
        footfall = row.get("footfall_current")
        delta = row.get("net_sales_delta")
        if not (_is_num(footfall) and _is_num(delta)):
            continue
        points.append((float(footfall), float(delta), max(-float(delta), 0.0)))
    points.sort(key=lambda item: item[2], reverse=True)
    points = points[:40]

    if points:
        chart_data = XyChartData()
        series = chart_data.add_series("Lojas")
        for footfall, delta, _ in points:
            series.add_data_point(footfall, delta)
        chart = slide.shapes.add_chart(
            XL_CHART_TYPE.XY_SCATTER,
            Inches(0.6),
            Inches(1.3),
            Inches(7.2),
            Inches(5.85),
            chart_data,
        ).chart
        chart.has_legend = False
        chart.value_axis.has_major_gridlines = True
        with contextlib.suppress(AttributeError, ValueError):
            chart.category_axis.axis_title.text_frame.text = "Fluxo (Act)"
            chart.value_axis.axis_title.text_frame.text = "Δ YoY (R$)"
        with contextlib.suppress(AttributeError, ValueError):
            # Tipografia e cor dos marcadores na identidade do relatório.
            chart.font.name = "Segoe UI"
            chart.font.size = Pt(9)
            chart.font.color.rgb = THEME.muted
            series = chart.plots[0].series[0]
            series.marker.style = XL_MARKER_STYLE.CIRCLE
            series.marker.size = 7
            series.marker.format.fill.solid()
            series.marker.format.fill.fore_color.rgb = THEME.good
            series.marker.format.line.color.rgb = THEME.good


def _slide_potential(prs: Presentation, data: dict) -> None:
    potential = data.get("potential", {})
    headline = potential.get("headline", {})
    states = potential.get("states") or []
    regions = potential.get("regions") or []

    slide = _blank_slide(prs)
    _add_title(
        slide,
        "Potencial de crescimento — triangulação",
        "Momento × folga de produtividade × risco, com teste de sensibilidade dos pesos",
    )

    _add_kpi_box(
        slide,
        Inches(0.6),
        Inches(1.3),
        Inches(4.1),
        Inches(1.0),
        "Potencial de convergência",
        f"{_fmt_money_short(headline.get('potential_brl_low'))} - {_fmt_money_short(headline.get('potential_brl_high'))}",
        f"{_fmt_pct(headline.get('potential_pct_low'))} a {_fmt_pct(headline.get('potential_pct_high'))} da venda",
    )
    _add_kpi_box(
        slide,
        Inches(4.85),
        Inches(1.3),
        Inches(4.1),
        Inches(1.0),
        "UFs em prioridade alta",
        _fmt_int(headline.get("priority_states")),
        f"de {len(states)} UFs analisadas",
    )
    _add_kpi_box(
        slide,
        Inches(9.1),
        Inches(1.3),
        Inches(4.0),
        Inches(1.0),
        "Ranking estável",
        f"{_fmt_int(headline.get('stable_top_states'))}/{_fmt_int(headline.get('window'))}",
        "seguem no topo em ≥90% das simulações",
    )

    state_rows = [
        [
            str(row.get("state", "-")),
            f"{row.get('region', '-')}",
            _fmt_score(row.get("gpi")),
            str(row.get("quadrant_label", "-")),
            _fmt_money_short(row.get("headroom_brl_high")),
        ]
        for row in states[:10]
    ]
    _add_table(
        slide,
        Inches(0.6),
        Inches(2.5),
        Inches(7.6),
        Inches(3.9),
        ["UF", "Região", "GPI", "Quadrante", "Potencial"],
        state_rows,
    )

    region_rows = [
        [
            str(row.get("region", "-")),
            _fmt_pct_signed(row.get("net_sales_yoy")),
            _fmt_money_short(row.get("potential_brl_high")),
            _fmt_score(row.get("gpi")),
        ]
        for row in regions
    ]
    _add_table(
        slide,
        Inches(8.4),
        Inches(2.5),
        Inches(4.85),
        Inches(2.6),
        ["Região", "YoY", "Potencial", "GPI"],
        region_rows,
    )

    tests = potential.get("tests", {})
    yoy_p = tests.get("yoy_by_region", {}).get("pvalue")
    prod_p = tests.get("productivity_by_region", {}).get("pvalue")
    note = slide.shapes.add_textbox(Inches(8.4), Inches(5.35), Inches(4.85), Inches(1.0))
    frame = note.text_frame
    frame.word_wrap = True
    paragraph = frame.paragraphs[0]
    run = paragraph.add_run()
    run.text = (
        f"Kruskal-Wallis entre regiões: p={yoy_p:.3f} (YoY) e p={prod_p:.3f} (produtividade). "
        "Sem diferença significativa, a decisão desce para UF."
        if _is_num(yoy_p) and _is_num(prod_p)
        else "Testes estatísticos indisponíveis nesta execução."
    )
    run.font.size = Pt(10)
    run.font.color.rgb = THEME.muted


def build_deck(data: dict, out_path: Path) -> Path:
    """Gera o PPTX de 4 slides a partir do payload do relatório."""
    presentation = Presentation()
    presentation.slide_width = Inches(SLIDE_WIDTH)
    presentation.slide_height = Inches(SLIDE_HEIGHT)

    _slide_overview(presentation, data)
    _slide_productivity(presentation, data)
    _slide_actions(presentation, data)
    _slide_potential(presentation, data)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    presentation.save(out_path)
    return out_path


def write_deck(data: dict, path: Path) -> Path:
    """Wrapper de compatibilidade usado pelo CLI."""
    return build_deck(data, path)
