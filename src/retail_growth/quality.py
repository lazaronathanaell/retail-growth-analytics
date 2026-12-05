"""Relatório de qualidade de dados (data readiness).

Antes de qualquer insight, o pipeline precisa responder: *podemos confiar nesta
base?* Cada verificação vira uma linha auditável com severidade, em vez de um
``dropna()`` silencioso que esconde o problema.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from retail_growth.schema import NON_NEGATIVE_COLUMNS, NUMERIC_COLUMNS, VALID_STATES
from retail_growth.segmentation import FLAG_MISSING
from retail_growth.stats import robust_z

SEVERITY_OK = "ok"
SEVERITY_WARN = "warn"
SEVERITY_ERROR = "error"


@dataclass(frozen=True, slots=True)
class Check:
    """Uma verificação de qualidade com resultado acionável."""

    code: str
    label: str
    severity: str
    count: int
    detail: str


@dataclass
class QualityReport:
    """Conjunto de verificações + resumo executivo."""

    checks: list[Check] = field(default_factory=list)
    n_rows: int = 0
    n_stores: int = 0
    n_states: int = 0

    @property
    def status(self) -> str:
        if any(c.severity == SEVERITY_ERROR for c in self.checks):
            return SEVERITY_ERROR
        if any(c.severity == SEVERITY_WARN for c in self.checks):
            return SEVERITY_WARN
        return SEVERITY_OK

    @property
    def is_ready(self) -> bool:
        return self.status != SEVERITY_ERROR

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "code": c.code,
                    "check": c.label,
                    "severity": c.severity,
                    "count": c.count,
                    "detail": c.detail,
                }
                for c in self.checks
            ]
        )

    def summary(self) -> dict[str, object]:
        return {
            "status": self.status,
            "is_ready": self.is_ready,
            "rows": self.n_rows,
            "stores": self.n_stores,
            "states": self.n_states,
            "errors": sum(c.severity == SEVERITY_ERROR for c in self.checks),
            "warnings": sum(c.severity == SEVERITY_WARN for c in self.checks),
        }


def _check_missing(frame: pd.DataFrame) -> Check:
    counts = {column: int(frame[column].isna().sum()) for column in NUMERIC_COLUMNS}
    total = sum(counts.values())
    offenders = {c: n for c, n in counts.items() if n}
    severity = SEVERITY_WARN if total else SEVERITY_OK
    detail = "sem lacunas" if not total else ", ".join(f"{c}={n}" for c, n in offenders.items())
    return Check("missing_values", "Valores ausentes em colunas numéricas", severity, total, detail)


def _check_duplicates(frame: pd.DataFrame) -> Check:
    duplicates = int(frame["store_id"].duplicated(keep=False).sum())
    severity = SEVERITY_ERROR if duplicates else SEVERITY_OK
    detail = f"{duplicates} linha(s) com store_id repetido" if duplicates else "store_id é chave única"
    return Check("duplicate_store_id", "Unicidade da chave de loja", severity, duplicates, detail)


def _check_area(frame: pd.DataFrame, min_area_m2: float) -> Check:
    invalid = int((frame["area_m2"].isna() | frame["area_m2"].lt(min_area_m2)).sum())
    severity = SEVERITY_WARN if invalid else SEVERITY_OK
    detail = (
        f"{invalid} loja(s) sem área válida (<= {min_area_m2:g} m²) — excluídas da venda/m²"
        if invalid
        else "todas as lojas têm área válida"
    )
    return Check("invalid_area", "Área de vendas válida (m²)", severity, invalid, detail)


def _check_non_negative(frame: pd.DataFrame) -> Check:
    offenders: list[str] = []
    total = 0
    for column in NON_NEGATIVE_COLUMNS:
        negative = int(frame[column].lt(0).sum())
        if negative:
            offenders.append(f"{column}={negative}")
            total += negative
    severity = SEVERITY_ERROR if total else SEVERITY_OK
    detail = ", ".join(offenders) if offenders else "nenhum valor negativo nas medidas"
    return Check("negative_measures", "Medidas não negativas", severity, total, detail)


def _check_tickets_vs_footfall(frame: pd.DataFrame) -> Check:
    invalid = int(
        (
            (frame["transactions_current"] > frame["footfall_current"])
            | (frame["transactions_previous"] > frame["footfall_previous"])
        ).sum()
    )
    severity = SEVERITY_ERROR if invalid else SEVERITY_OK
    detail = (
        f"{invalid} loja(s) com tickets > fluxo (conversão > 100%)" if invalid else "tickets sempre <= fluxo"
    )
    return Check("transactions_above_footfall", "Coerência tickets x fluxo", severity, invalid, detail)


def _check_outliers(values: pd.Series, code: str, label: str, *, log_scale: bool = False) -> Check:
    """Outliers por z-score robusto; ``log_scale`` para métricas assimétricas."""
    numeric = pd.to_numeric(values, errors="coerce")
    if log_scale:
        numeric = np.log(numeric.where(numeric > 0))
    if numeric.dropna().empty:
        return Check(code, label, SEVERITY_OK, 0, "sem base para avaliar")
    z = robust_z(numeric)
    outliers = int((z.abs() > 3.5).sum())
    severity = SEVERITY_WARN if outliers else SEVERITY_OK
    detail = (
        f"{outliers} valor(es) com |z robusto| > 3.5 (mantidos na análise)"
        if outliers
        else "distribuição sem outliers extremos"
    )
    return Check(code, label, severity, outliers, detail)


def _check_state_coverage(frame: pd.DataFrame) -> Check:
    present = {str(s).upper() for s in frame["state"].dropna().unique()}
    missing = sorted(VALID_STATES - present)
    unknown = sorted(present - VALID_STATES)
    severity = SEVERITY_WARN if (missing or unknown) else SEVERITY_OK
    parts = []
    if missing:
        parts.append(f"UFs ausentes: {', '.join(missing)}")
    if unknown:
        parts.append(f"siglas desconhecidas: {', '.join(unknown)}")
    detail = "; ".join(parts) if parts else "27 UFs presentes"
    return Check("state_coverage", "Cobertura geográfica", severity, len(missing) + len(unknown), detail)


def _check_zero_denominators(frame: pd.DataFrame) -> Check:
    columns = ["net_sales_previous", "footfall_previous", "transactions_previous"]
    total = sum(int(frame[column].eq(0).sum()) for column in columns)
    severity = SEVERITY_WARN if total else SEVERITY_OK
    detail = f"{total} denominador(es) zero — variações ficam NaN" if total else "nenhum denominador zero"
    return Check("zero_denominators", "Denominadores de variação", severity, total, detail)


def _check_decomposition(frame: pd.DataFrame) -> Check:
    residual = frame["contrib_residual"].abs()
    valid = residual.dropna()
    if valid.empty:
        return Check("decomposition_residual", "Fechamento da decomposição", SEVERITY_OK, 0, "sem base")
    worst = float(valid.max())
    tolerance = 1e-6
    failing = int((valid > tolerance).sum())
    severity = SEVERITY_ERROR if failing else SEVERITY_OK
    detail = f"resíduo máximo {worst:.2e} (tolerância {tolerance:.0e})"
    return Check("decomposition_residual", "Fechamento da decomposição", severity, failing, detail)


def build_quality_report(
    frame: pd.DataFrame,
    metrics: pd.DataFrame,
    *,
    min_area_m2: float = 1.0,
) -> QualityReport:
    """Executa todas as verificações sobre a base bruta e a base de métricas."""
    checks = [
        _check_missing(frame),
        _check_duplicates(frame),
        _check_area(frame, min_area_m2),
        _check_non_negative(frame),
        _check_tickets_vs_footfall(frame),
        _check_state_coverage(frame),
        _check_zero_denominators(frame),
        _check_outliers(
            metrics["sales_per_m2_current"],
            "area_outliers",
            "Outliers de venda/m²",
            log_scale=True,
        ),
        _check_outliers(metrics["net_sales_yoy"], "yoy_outliers", "Outliers de variação YoY"),
        _check_decomposition(metrics),
    ]
    return QualityReport(
        checks=checks,
        n_rows=len(frame),
        n_stores=int(frame["store_id"].nunique()),
        n_states=int(frame["state"].nunique()),
    )


def coverage_by_flag(metrics: pd.DataFrame, column: str = "productivity_flag_vs_state") -> dict[str, int]:
    """Contagem de lojas por classe (útil para os cartões de resumo)."""
    counts = metrics[column].value_counts(dropna=False).to_dict()
    return {str(k): int(v) for k, v in counts.items() if str(k) != FLAG_MISSING}


def max_abs(values: pd.Series) -> float:
    """Máximo em valor absoluto, tolerando séries vazias."""
    clean = values.dropna()
    return float(np.abs(clean).max()) if not clean.empty else 0.0
