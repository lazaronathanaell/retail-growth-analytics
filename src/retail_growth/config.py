"""Configuração tipada do pipeline.

Todos os parâmetros que mudam um número de negócio ficam em
``config/analysis.toml``; este módulo só os carrega e valida. Nenhuma etapa
analítica tem constante mágica embutida.
"""

from __future__ import annotations

import hashlib
import json
import tomllib
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_PATH = Path("config/analysis.toml")


class ConfigError(ValueError):
    """Configuração inválida (pesos, quantis ou limites inconsistentes)."""


@dataclass(frozen=True, slots=True)
class DataConfig:
    min_area_m2: float = 1.0


@dataclass(frozen=True, slots=True)
class ProductivityConfig:
    threshold_pct: float = 0.20


@dataclass(frozen=True, slots=True)
class PriorityConfig:
    top_n: int = 20
    traffic_weight: float = 0.10


@dataclass(frozen=True, slots=True)
class PotentialConfig:
    benchmark_base: str = "p50"
    benchmark_target: str = "p75"
    weight_momentum: float = 0.40
    weight_headroom: float = 0.40
    weight_risk: float = 0.20
    n_simulations: int = 2000
    n_bootstrap: int = 400
    seed: int = 42
    rank_window: int = 10
    shrinkage_k: float = 10.0
    fdr_alpha: float = 0.05
    min_test_stores: int = 5

    @property
    def weights(self) -> tuple[float, float, float]:
        return (self.weight_momentum, self.weight_headroom, self.weight_risk)


@dataclass(frozen=True, slots=True)
class ReportConfig:
    top_n: int = 10
    chart_top_n: int = 6


@dataclass(frozen=True, slots=True)
class AnalysisConfig:
    data: DataConfig = DataConfig()
    productivity: ProductivityConfig = ProductivityConfig()
    priority: PriorityConfig = PriorityConfig()
    potential: PotentialConfig = PotentialConfig()
    report: ReportConfig = ReportConfig()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def fingerprint(self) -> str:
        """Hash estável da configuração (vai para o relatório como proveniência)."""
        payload = json.dumps(self.to_dict(), sort_keys=True).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()[:12]


def _build(cls: type, data: dict[str, Any], *, section: str) -> Any:
    known = {f.name for f in fields(cls)}
    unknown = set(data) - known
    if unknown:
        raise ConfigError(f"Chave(s) desconhecida(s) em [{section}]: {sorted(unknown)}")
    return cls(**{k: v for k, v in data.items() if k in known})


def _validate(config: AnalysisConfig) -> None:
    potential = config.potential
    total = sum(potential.weights)
    if abs(total - 1.0) > 1e-9:
        raise ConfigError(
            "Pesos do potencial devem somar 1.0 "
            f"(weight_momentum + weight_headroom + weight_risk = {total:.4f})."
        )
    if any(w < 0 for w in potential.weights):
        raise ConfigError("Pesos do potencial não podem ser negativos.")
    for name in ("benchmark_base", "benchmark_target"):
        if getattr(potential, name) not in {"p25", "p50", "median", "p75", "p90"}:
            raise ConfigError(f"[potential] {name} inválido: {getattr(potential, name)!r}.")
    if config.productivity.threshold_pct <= 0:
        raise ConfigError("[productivity] threshold_pct deve ser positivo.")
    if config.data.min_area_m2 <= 0:
        raise ConfigError("[data] min_area_m2 deve ser positivo.")
    if potential.n_simulations < 0:
        raise ConfigError("[potential] n_simulations não pode ser negativo.")
    if potential.n_bootstrap < 0:
        raise ConfigError("[potential] n_bootstrap não pode ser negativo.")
    if not 0 < potential.fdr_alpha < 1:
        raise ConfigError("[potential] fdr_alpha deve estar entre 0 e 1.")
    if potential.min_test_stores < 1:
        raise ConfigError("[potential] min_test_stores deve ser >= 1.")
    if config.priority.top_n < 1 or config.report.top_n < 1:
        raise ConfigError("top_n deve ser >= 1.")


def load_config(path: Path | str | None = None) -> AnalysisConfig:
    """Carrega a configuração de um TOML, caindo para os defaults se ausente."""
    config_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    sections: dict[str, Any] = {}
    if config_path.is_file():
        with config_path.open("rb") as handle:
            sections = tomllib.load(handle)
        known = {f.name for f in fields(AnalysisConfig)}
        unknown = set(sections) - known
        if unknown:
            raise ConfigError(f"Seção(ões) desconhecida(s) no TOML: {sorted(unknown)}")

    config = AnalysisConfig(
        data=_build(DataConfig, sections.get("data", {}), section="data"),
        productivity=_build(ProductivityConfig, sections.get("productivity", {}), section="productivity"),
        priority=_build(PriorityConfig, sections.get("priority", {}), section="priority"),
        potential=_build(PotentialConfig, sections.get("potential", {}), section="potential"),
        report=_build(ReportConfig, sections.get("report", {}), section="report"),
    )
    _validate(config)
    return config
