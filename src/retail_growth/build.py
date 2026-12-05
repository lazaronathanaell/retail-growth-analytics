"""Orquestração das saídas: um ``Analysis`` -> Excel + Markdown + site + PPTX."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from retail_growth.pipeline import Analysis
from retail_growth.reporting.dataset import build_report_data
from retail_growth.reporting.excel import write_workbook
from retail_growth.reporting.html import write_site
from retail_growth.reporting.insights import build_insights
from retail_growth.reporting.markdown import write_executive_report
from retail_growth.reporting.pptx import write_deck


@dataclass(frozen=True, slots=True)
class BuildArtifacts:
    """Caminhos gerados por uma execução (o CLI imprime isto no final)."""

    outdir: Path
    workbook: Path
    executive_report: Path
    slides: Path
    site_index: Path
    site_dir: Path


def build_outputs(
    analysis: Analysis,
    outdir: Path,
    *,
    source_label: str,
    insights: dict[str, list[str]] | None = None,
) -> BuildArtifacts:
    """Gera todas as mídias a partir do mesmo payload — sem divergência entre elas."""
    outdir.mkdir(parents=True, exist_ok=True)
    site_dir = outdir / "report"

    narrative = insights if insights is not None else build_insights(analysis)
    data = build_report_data(analysis, source_label=source_label)

    workbook = write_workbook(analysis, outdir / "retail_growth_analysis.xlsx")
    executive = write_executive_report(
        analysis, narrative, outdir / "relatorio.md", source_label=source_label
    )
    site_pages = write_site(data, narrative, site_dir)
    slides = write_deck(data, outdir / "retail_growth_slides.pptx")

    index = next((page for page in site_pages if page.name == "index.html"), site_pages[0])
    return BuildArtifacts(
        outdir=outdir,
        workbook=workbook,
        executive_report=executive,
        slides=slides,
        site_index=index,
        site_dir=site_dir,
    )
