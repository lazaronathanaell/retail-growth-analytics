"""Contrato da CLI: códigos de saída e efeitos colaterais."""

from __future__ import annotations

import logging
from pathlib import Path

from retail_growth.cli import main


def test_version_returns_zero(caplog) -> None:
    with caplog.at_level(logging.INFO, logger="retail_growth"):
        assert main(["version"]) == 0
    assert "retail-growth" in caplog.text


def test_anonymize_writes_dataset_and_provenance(tmp_path: Path, raw_frame) -> None:
    source = tmp_path / "raw.csv"
    raw_frame.to_csv(source, index=False)
    output = tmp_path / "out.csv"
    provenance = tmp_path / "prov.json"

    code = main(
        [
            "anonymize",
            "--input",
            str(source),
            "--output",
            str(output),
            "--provenance",
            str(provenance),
        ]
    )

    assert code == 0
    assert output.is_file()
    assert provenance.is_file()
    header = output.read_text(encoding="utf-8-sig").splitlines()[0]
    assert "store_id" in header


def test_qa_returns_zero_for_usable_base(tmp_path: Path, raw_frame) -> None:
    source = tmp_path / "raw.csv"
    raw_frame.to_csv(source, index=False)
    assert main(["qa", "--input", str(source)]) == 0


def test_missing_input_returns_error_code(caplog) -> None:
    assert main(["qa", "--input", "nao-existe.csv"]) == 2
    assert "Erro" in caplog.text


def test_schema_error_returns_error_code(tmp_path: Path, caplog) -> None:
    broken = tmp_path / "broken.csv"
    broken.write_text("only_one_column\n1\n", encoding="utf-8")
    assert main(["qa", "--input", str(broken)]) == 2
    assert "Colunas obrigatórias ausentes" in caplog.text
