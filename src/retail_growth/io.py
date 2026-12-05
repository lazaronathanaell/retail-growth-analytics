"""Leitura e escrita de dados na borda do sistema.

Toda entrada passa por aqui: Excel/CSV -> cabeçalhos canônicos -> validação de
esquema -> conversão numérica. Assim as camadas de análise recebem sempre o
mesmo contrato.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from retail_growth.schema import (
    NUMERIC_COLUMNS,
    normalize_columns,
    validate_schema,
)

SUPPORTED_SUFFIXES = frozenset({".xlsx", ".xls", ".xlsm", ".csv"})
DEFAULT_RAW_DIR = Path("data/raw")
DEFAULT_DATASET = Path("data/retail_stores.csv")


class DataSourceError(FileNotFoundError):
    """Arquivo de entrada não encontrado ou em formato não suportado."""


@dataclass(frozen=True, slots=True)
class LoadedDataset:
    """Resultado da ingestão, com proveniência para o relatório."""

    frame: pd.DataFrame
    source: Path
    sheet: str | None
    column_map: dict[str, str] = field(default_factory=dict)
    raw_rows: int = 0

    @property
    def n_rows(self) -> int:
        return len(self.frame)


def _read_frame(path: Path, sheet: str | None) -> tuple[pd.DataFrame, str | None]:
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise DataSourceError(
            f"Formato não suportado: {path.suffix!r}. Use um de {sorted(SUPPORTED_SUFFIXES)}."
        )
    if suffix == ".csv":
        return pd.read_csv(path, encoding="utf-8-sig"), None

    book = pd.ExcelFile(path)
    target = sheet or book.sheet_names[0]
    if target not in book.sheet_names:
        raise DataSourceError(f"Aba {target!r} não existe em {path.name}. Disponíveis: {book.sheet_names}")
    return pd.read_excel(path, sheet_name=target), target


def _coerce_dtypes(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    for column in NUMERIC_COLUMNS:
        out[column] = pd.to_numeric(out[column], errors="coerce")
        if out[column].isna().all():
            raise ValueError(f"Coluna {column!r} ficou vazia após conversão numérica — verifique o formato.")
    for column in ("store_id", "state", "region"):
        out[column] = out[column].astype("string").str.strip()
    out["store_id"] = out["store_id"].str.upper()
    out["state"] = out["state"].str.upper()
    out["region"] = out["region"].str.title()
    return out


def load_dataset(path: Path | str, sheet: str | None = None) -> LoadedDataset:
    """Lê um arquivo, normaliza colunas e valida o contrato.

    Levanta :class:`retail_growth.schema.SchemaError` se faltar coluna e
    :class:`DataSourceError` se o arquivo não existir/suportado.
    """
    source = Path(path)
    if not source.is_file():
        raise DataSourceError(f"Arquivo de entrada não encontrado: {source}")

    raw, used_sheet = _read_frame(source, sheet)
    raw_rows = len(raw)
    normalized, column_map = normalize_columns(raw)

    # Valida antes de tocar em qualquer coluna: a mensagem de erro precisa listar
    # tudo o que falta, não estourar com KeyError na primeira coluna ausente.
    validate_schema(normalized)
    normalized = normalized.dropna(how="all", subset=["store_id"])
    frame = _coerce_dtypes(normalized)

    return LoadedDataset(
        frame=frame.reset_index(drop=True),
        source=source,
        sheet=used_sheet,
        column_map=column_map,
        raw_rows=raw_rows,
    )


def resolve_input(explicit: Path | str | None, *, raw_dir: Path = DEFAULT_RAW_DIR) -> Path:
    """Resolve o arquivo de entrada padrão quando o usuário não informa um.

    Ordem de preferência: caminho explícito -> dataset publicado
    (``data/retail_stores.csv``) -> primeiro arquivo suportado em ``data/raw``.
    """
    if explicit is not None:
        path = Path(explicit)
        if not path.is_file():
            raise DataSourceError(f"Arquivo de entrada não encontrado: {path}")
        return path
    if DEFAULT_DATASET.is_file():
        return DEFAULT_DATASET
    if raw_dir.is_dir():
        candidates = sorted(
            p for p in raw_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES
        )
        if candidates:
            return candidates[0]
    raise DataSourceError(
        f"Nenhum dataset encontrado ({DEFAULT_DATASET} ou {raw_dir}/) e nenhum --input informado. "
        "Rode `retail-growth anonymize` ou coloque o XLSX em data/raw/."
    )


def frame_to_records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Converte um DataFrame em registros JSON-safe (NaN/inf -> ``None``)."""
    clean = frame.replace([np.inf, -np.inf], np.nan).astype(object)
    clean = clean.where(pd.notna(clean), None)
    return clean.to_dict(orient="records")


def sanitize_json(value: Any) -> Any:
    """Converte recursivamente tipos numpy/NaN em JSON válido (``null``)."""
    if isinstance(value, dict):
        return {str(key): sanitize_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_json(item) for item in value]
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
    if isinstance(value, float):
        return value if np.isfinite(value) else None
    return value


def write_json(path: Path, payload: Any) -> Path:
    """Serializa JSON UTF-8 legível (sem NaN, que quebra ``JSON.parse``)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(sanitize_json(payload), ensure_ascii=False, indent=2, allow_nan=False)
    path.write_text(text, encoding="utf-8")
    return path


def write_dataframe(frame: pd.DataFrame, path: Path) -> Path:
    """Persiste um DataFrame em CSV UTF-8 (BOM para abrir no Excel pt-BR)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False, encoding="utf-8-sig")
    return path
