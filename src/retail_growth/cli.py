"""Interface de linha de comando (``retail-growth``).

Três comandos cobrem o ciclo completo:

* ``anonymize`` — transforma o extrato bruto no dataset publicável.
* ``qa``        — valida a base e imprime o relatório de qualidade.
* ``analyze``   — roda o pipeline e gera todas as saídas.
"""

from __future__ import annotations

import argparse
import contextlib
import logging
import sys
from pathlib import Path

from retail_growth import __version__
from retail_growth.build import build_outputs
from retail_growth.config import ConfigError, load_config
from retail_growth.deidentify import deidentify
from retail_growth.io import DataSourceError, load_dataset, resolve_input, write_dataframe, write_json
from retail_growth.pipeline import run_from_path
from retail_growth.schema import SchemaError

LOGGER = logging.getLogger("retail_growth")
DEFAULT_OUTDIR = Path("build")
DEFAULT_DATASET = Path("data/retail_stores.csv")
DEFAULT_PROVENANCE = Path("data/deidentify_report.json")


def _configure_logging(verbose: bool) -> None:
    """Configura log em UTF-8 (o console do Windows usa cp1252 por padrão)."""
    stream = sys.stdout
    if hasattr(stream, "reconfigure"):
        # pragma: no cover - depende do console do SO
        with contextlib.suppress(ValueError, OSError):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(message)s",
        stream=stream,
    )


def _cmd_analyze(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    source = resolve_input(args.input)
    LOGGER.info("Lendo %s", source)
    analysis = run_from_path(source, config, sheet=args.sheet)

    LOGGER.info(
        "%d lojas | %d UFs | YoY %+.2f%% | qualidade: %s",
        analysis.totals["stores"],
        analysis.by_state["state"].nunique(),
        analysis.totals["net_sales_yoy"] * 100,
        analysis.quality.status,
    )

    artifacts = build_outputs(analysis, Path(args.outdir), source_label=source.as_posix())
    LOGGER.info("")
    LOGGER.info("Saídas em %s:", artifacts.outdir.resolve())
    LOGGER.info("  Excel      %s", artifacts.workbook)
    LOGGER.info("  Relatório  %s", artifacts.executive_report)
    LOGGER.info("  Site       %s", artifacts.site_index)
    LOGGER.info("  Slides     %s", artifacts.slides)
    return 0


def _cmd_qa(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    source = resolve_input(args.input)
    analysis = run_from_path(source, config, sheet=args.sheet)

    frame = analysis.quality.to_frame()
    width = max(len(str(value)) for value in frame["check"])
    LOGGER.info("Qualidade da base: %s", source)
    LOGGER.info("%s  %-8s %s", "Verificação".ljust(width), "Status", "Detalhe")
    for _, row in frame.iterrows():
        LOGGER.info("%s  %-8s %s", str(row["check"]).ljust(width), row["severity"], row["detail"])
    LOGGER.info("")
    LOGGER.info("Status final: %s", analysis.quality.status.upper())
    return 0 if analysis.quality.is_ready else 1


def _cmd_anonymize(args: argparse.Namespace) -> int:
    loaded = load_dataset(args.input, sheet=args.sheet)
    result = deidentify(loaded.frame, seed=args.seed)

    output = write_dataframe(result.frame, Path(args.output))
    provenance = {
        "source": Path(args.input).as_posix(),
        "output": output.as_posix(),
        "metadata": result.metadata,
        "utility": result.utility,
        "note": (
            "Utility report: correlação de posto entre os datasets, diferença máxima de YoY, "
            "sobreposição do top-20 e razão do total de vendas. Valores próximos de 1 (correlação) "
            "e de 0 (diferença) indicam que as conclusões são preservadas."
        ),
    }
    if not args.no_provenance:
        write_json(Path(args.provenance), provenance)

    LOGGER.info("Dataset anonimizado: %s (%d lojas)", output, len(result.frame))
    LOGGER.info(
        "Utilidade: spearman vendas %.4f | produtividade %.4f | ΔYoY máx %.2e | top-20 %.0f%%",
        result.utility["spearman_sales"],
        result.utility["spearman_productivity"],
        result.utility["max_abs_yoy_diff"],
        result.utility["top_overlap"] * 100,
    )
    return 0


def _cmd_version(_: argparse.Namespace) -> int:
    LOGGER.info("retail-growth %s", __version__)
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Constrói o parser (exposto para testes e para `--help`)."""
    parser = argparse.ArgumentParser(
        prog="retail-growth",
        description="Diagnóstico de performance e potencial de crescimento — varejo nacional.",
    )
    parser.add_argument("--verbose", "-v", action="store_true", help="Log detalhado.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze = subparsers.add_parser("analyze", help="Roda o pipeline e gera Excel, site e slides.")
    analyze.add_argument("--input", "-i", default=None, help="XLSX/CSV de entrada.")
    analyze.add_argument("--sheet", default=None, help="Nome da aba (Excel).")
    analyze.add_argument("--config", "-c", default="config/analysis.toml", help="TOML de parâmetros.")
    analyze.add_argument("--outdir", "-o", default=str(DEFAULT_OUTDIR), help="Diretório de saída.")
    analyze.set_defaults(func=_cmd_analyze)

    qa = subparsers.add_parser("qa", help="Valida a base e imprime o relatório de qualidade.")
    qa.add_argument("--input", "-i", default=None, help="XLSX/CSV de entrada.")
    qa.add_argument("--sheet", default=None, help="Nome da aba (Excel).")
    qa.add_argument("--config", "-c", default="config/analysis.toml", help="TOML de parâmetros.")
    qa.set_defaults(func=_cmd_qa)

    anonymize = subparsers.add_parser(
        "anonymize", help="Gera o dataset publicável a partir do extrato bruto."
    )
    anonymize.add_argument("--input", "-i", required=True, help="XLSX/CSV bruto.")
    anonymize.add_argument("--sheet", default=None, help="Nome da aba (Excel).")
    anonymize.add_argument("--output", "-o", default=str(DEFAULT_DATASET), help="CSV de saída.")
    anonymize.add_argument(
        "--provenance", default=str(DEFAULT_PROVENANCE), help="JSON com evidência de utilidade."
    )
    anonymize.add_argument("--seed", type=int, default=42, help="Semente do ruído/seudônimos.")
    anonymize.add_argument("--no-provenance", action="store_true", help="Não escreve o JSON de proveniência.")
    anonymize.set_defaults(func=_cmd_anonymize)

    version = subparsers.add_parser("version", help="Mostra a versão.")
    version.set_defaults(func=_cmd_version)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada do console script."""
    parser = build_parser()
    args = parser.parse_args(argv)
    _configure_logging(getattr(args, "verbose", False))

    try:
        return int(args.func(args))
    except (SchemaError, DataSourceError, ConfigError, FileNotFoundError, ValueError) as error:
        LOGGER.error("Erro: %s", error)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
