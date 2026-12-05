"""Formatação numérica pt-BR (fonte única para Markdown, HTML e PPTX)."""

from __future__ import annotations

import math


def is_number(value: object) -> bool:
    """True para números finitos (aceita ``numpy`` scalar)."""
    try:
        return value is not None and math.isfinite(float(value))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False


def number(value: object, *, decimals: int = 0) -> str:
    """Formata com separador de milhar ``.`` e decimal ``,``.

    Zera o "zero negativo" (``-0,0%``) que confunde a leitura de uma variação
    estatisticamente indistinguível de zero.
    """
    if not is_number(value):
        return "-"
    amount = float(value)
    if abs(amount) < 0.5 * 10 ** (-decimals):
        amount = 0.0
    text = f"{amount:,.{decimals}f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def integer(value: object) -> str:
    return number(value, decimals=0)


def brl(value: object, *, decimals: int = 0) -> str:
    """Valor monetário completo: ``R$ 1.234.567``."""
    if not is_number(value):
        return "-"
    return f"R$ {number(value, decimals=decimals)}"


def compact_brl(value: object, *, decimals: int = 1) -> str:
    """Valor monetário compacto: ``R$ 8,7 bi``, ``R$ 234,5 mi``, ``R$ 12,3 mil``."""
    if not is_number(value):
        return "-"
    amount = float(value)
    sign = "-" if amount < 0 else ""
    size = abs(amount)
    if size >= 1_000_000_000:
        return f"{sign}R$ {number(size / 1_000_000_000, decimals=decimals)} bi"
    if size >= 1_000_000:
        return f"{sign}R$ {number(size / 1_000_000, decimals=decimals)} mi"
    if size >= 1_000:
        return f"{sign}R$ {number(size / 1_000, decimals=decimals)} mil"
    return f"{sign}R$ {number(size, decimals=0)}"


def pct(value: object, *, decimals: int = 1, signed: bool = True) -> str:
    """Percentual: ``+1,2%`` / ``-0,4%``."""
    if not is_number(value):
        return "-"
    amount = float(value) * 100.0
    prefix = "+" if (signed and amount > 0) else ""
    return f"{prefix}{number(amount, decimals=decimals)}%"


def score(value: object, *, decimals: int = 1) -> str:
    """Pontuação 0-100 (índices, percentis)."""
    return number(value, decimals=decimals)


def truncate(text: str, limit: int) -> str:
    """Corta um texto preservando palavra completa."""
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0] + "…"
