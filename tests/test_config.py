"""Configuração: defaults, validação e fingerprint."""

from __future__ import annotations

from pathlib import Path

import pytest

from retail_growth.config import AnalysisConfig, ConfigError, load_config


def test_defaults_are_valid() -> None:
    config = AnalysisConfig()
    assert sum(config.potential.weights) == pytest.approx(1.0)


def test_loads_project_config() -> None:
    config = load_config(Path(__file__).resolve().parents[1] / "config" / "analysis.toml")
    assert config.productivity.threshold_pct == pytest.approx(0.20)
    assert config.potential.n_simulations == 2000


def test_weights_must_sum_to_one(tmp_path: Path) -> None:
    path = tmp_path / "bad.toml"
    path.write_text("[potential]\nweight_momentum = 0.9\nweight_headroom = 0.9\nweight_risk = 0.2\n")
    with pytest.raises(ConfigError, match="somar 1.0"):
        load_config(path)


def test_unknown_section_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "bad.toml"
    path.write_text("[nao_existe]\nvalor = 1\n")
    with pytest.raises(ConfigError, match="desconhecida"):
        load_config(path)


def test_unknown_key_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "bad.toml"
    path.write_text("[productivity]\nthreshold_pct = 0.1\ntypo = 1\n")
    with pytest.raises(ConfigError, match="desconhecida"):
        load_config(path)


def test_missing_file_falls_back_to_defaults(tmp_path: Path) -> None:
    config = load_config(tmp_path / "does-not-exist.toml")
    assert config == AnalysisConfig()


def test_fingerprint_is_stable_and_sensitive() -> None:
    from dataclasses import replace

    from retail_growth.config import ReportConfig

    base = AnalysisConfig()
    assert base.fingerprint() == AnalysisConfig().fingerprint()
    changed = replace(base, report=ReportConfig(top_n=99))
    assert changed.fingerprint() != base.fingerprint()
