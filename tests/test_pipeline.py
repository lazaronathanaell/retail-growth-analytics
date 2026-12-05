"""Integração: do CSV à pasta de entrega (Excel, Markdown, site e slides)."""

from __future__ import annotations

import json

import openpyxl
import pytest
from pptx import Presentation

from retail_growth.build import build_outputs
from retail_growth.cli import build_parser
from retail_growth.io import load_dataset
from retail_growth.pipeline import run_analysis
from retail_growth.reporting.dataset import build_report_data
from retail_growth.reporting.insights import build_insights


@pytest.fixture(scope="module")
def artifacts(raw_frame, config, tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("build")
    csv = tmp_path / "dataset.csv"
    raw_frame.to_csv(csv, index=False)
    analysis = run_analysis(load_dataset(csv), config)
    return build_outputs(analysis, tmp_path / "out", source_label=csv.as_posix()), analysis


def test_all_artifacts_exist(artifacts) -> None:
    built, _ = artifacts
    assert built.workbook.is_file()
    assert built.executive_report.is_file()
    assert built.slides.is_file()
    assert built.site_index.is_file()
    for page in ("index.html", "produtividade.html", "acoes.html", "potencial.html"):
        assert (built.site_dir / page).is_file()
    assert (built.site_dir / "data.json").is_file()
    assert (built.site_dir / "assets" / "d3.min.js").is_file()


def test_report_payload_is_json_safe(artifacts) -> None:
    built, _ = artifacts
    payload = json.loads((built.site_dir / "data.json").read_text(encoding="utf-8"))
    assert payload["meta"]["stores"] == 9
    assert payload["kpis"]["net_sales_current"] > 0
    assert len(payload["potential"]["states"]) == 4
    assert payload["quality"]["checks"]
    assert "nan" not in json.dumps(payload, allow_nan=False).lower()


def test_html_pages_use_the_payload(artifacts) -> None:
    built, _ = artifacts
    index = built.site_index.read_text(encoding="utf-8")
    assert "Retail Growth Analytics" in index
    assert "window.__RETAIL_GROWTH__" in (built.site_dir / "data.js").read_text(encoding="utf-8")
    for page in ("produtividade.html", "acoes.html", "potencial.html"):
        content = (built.site_dir / page).read_text(encoding="utf-8")
        assert 'href="./index.html"' in content


def test_markdown_report_is_complete(artifacts) -> None:
    built, _ = artifacts
    text = built.executive_report.read_text(encoding="utf-8")
    for section in ("Sumário executivo", "Triangulação", "Qualidade dos dados", "Como reproduzir"):
        assert section in text
    assert "| Loja |" in text
    assert "nan%" not in text.lower()
    assert "None" not in text


def test_workbook_has_business_sheets(artifacts) -> None:
    built, _ = artifacts
    workbook = openpyxl.load_workbook(built.workbook)
    for sheet in (
        "Resumo",
        "Base_Lojas",
        "Potencial_UF",
        "Sensibilidade",
        "Prioridades",
        "Qualidade",
        "Dicionario_Dados",
    ):
        assert sheet in workbook.sheetnames
    assert workbook["Base_Lojas"].freeze_panes == "A2"


def test_deck_has_four_slides(artifacts) -> None:
    built, _ = artifacts
    deck = Presentation(built.slides)
    assert len(deck.slides) == 4


def test_insights_cover_every_section(artifacts) -> None:
    _, analysis = artifacts
    insights = build_insights(analysis)
    assert set(insights) == {
        "rede",
        "oportunidades",
        "produtividade",
        "acoes",
        "potencial",
        "confianca",
    }
    assert all(messages for messages in insights.values())
    for messages in insights.values():
        for message in messages:
            assert message.text
            assert " nan " not in f" {message.text.lower()} "
            assert "None" not in message.text
            assert message.visual.get("type")


def test_report_data_matches_tables(artifacts) -> None:
    _, analysis = artifacts
    payload = build_report_data(analysis, source_label="synthetic.csv")
    assert payload["meta"]["config_fingerprint"] == analysis.config.fingerprint()
    assert len(payload["tables"]["stores"]) == len(analysis.stores)
    assert len(payload["tables"]["priorities"]) == min(analysis.config.priority.top_n, len(analysis.stores))


def test_cli_parser_accepts_commands() -> None:
    parser = build_parser()
    assert parser.parse_args(["version"]).command == "version"
    args = parser.parse_args(["analyze", "--outdir", "x"])
    assert args.outdir == "x"
    with pytest.raises(SystemExit):
        parser.parse_args(["comando-invalido"])
