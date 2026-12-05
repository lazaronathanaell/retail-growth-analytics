"""Métricas por loja — o núcleo analítico do projeto.

Regras invariantes desta camada:

* **Nada de divisão por zero**: denominadores ``0`` viram ``NaN`` e a loja fica
  explicitamente fora da métrica, em vez de gerar ``inf`` que contamina médias.
* **Área inválida é ausência de dado**, não zero: ``area_m2 <= min_area_m2``
  (o extrato usa ``-1`` como sentinela) é excluída do cálculo de venda/m².
* **Decomposição exata**: como
  ``vendas = fluxo × conversão × ticket médio``, então
  ``ln(vendas_act/vendas_ly) = ln(fluxo) + ln(conversão) + ln(ticket)``.
  As contribuições somam exatamente a variação de vendas — o resíduo existe
  apenas onde há ``NaN``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

#: Piso numérico para ``ln(0)``; pequeno o bastante para não afetar percentuais.
LOG_EPS = 1e-9

#: Colunas de contribuição logarítmica (somam a variação de vendas).
CONTRIBUTION_COLUMNS: tuple[str, ...] = (
    "contrib_footfall",
    "contrib_conversion",
    "contrib_avg_ticket",
)


def safe_divide(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    """Divisão que devolve ``NaN`` (e não ``inf``) quando o denominador é 0."""
    clean_denominator = denominator.replace(0, np.nan)
    return numerator / clean_denominator


def pct_change(current: pd.Series, previous: pd.Series) -> pd.Series:
    """Variação percentual ``current / previous - 1``."""
    return safe_divide(current, previous) - 1.0


def log_ratio(current: pd.Series, previous: pd.Series) -> pd.Series:
    """Variação em log natural, com clipping para evitar ``ln(0)``."""
    clipped_current = current.clip(lower=LOG_EPS)
    clipped_previous = previous.clip(lower=LOG_EPS)
    return np.log(clipped_current / clipped_previous)


def compute_store_metrics(frame: pd.DataFrame, *, min_area_m2: float = 1.0) -> pd.DataFrame:
    """Enriquece a base de lojas com deltas, índices, produtividade e contribuições.

    Parameters
    ----------
    frame:
        Base já normalizada (colunas canônicas de :mod:`retail_growth.schema`).
    min_area_m2:
        Área mínima aceita como válida. Abaixo disso a loja fica sem venda/m².

    Returns
    -------
    pandas.DataFrame
        Cópia da base com as colunas de métrica. Nenhuma linha é descartada.
    """
    out = frame.copy()

    # --- Deltas e variações das três alavancas -----------------------------
    out["net_sales_delta"] = out["net_sales_current"] - out["net_sales_previous"]
    out["net_sales_yoy"] = pct_change(out["net_sales_current"], out["net_sales_previous"])

    out["footfall_delta"] = out["footfall_current"] - out["footfall_previous"]
    out["footfall_yoy"] = pct_change(out["footfall_current"], out["footfall_previous"])

    out["transactions_delta"] = out["transactions_current"] - out["transactions_previous"]
    out["transactions_yoy"] = pct_change(out["transactions_current"], out["transactions_previous"])

    # --- Indicadores derivados ---------------------------------------------
    out["conversion_current"] = safe_divide(out["transactions_current"], out["footfall_current"])
    out["conversion_previous"] = safe_divide(out["transactions_previous"], out["footfall_previous"])
    out["conversion_yoy"] = pct_change(out["conversion_current"], out["conversion_previous"])

    out["avg_ticket_current"] = safe_divide(out["net_sales_current"], out["transactions_current"])
    out["avg_ticket_previous"] = safe_divide(out["net_sales_previous"], out["transactions_previous"])
    out["avg_ticket_yoy"] = pct_change(out["avg_ticket_current"], out["avg_ticket_previous"])

    # --- Produtividade do espaço -------------------------------------------
    out["area_valid"] = out["area_m2"].ge(min_area_m2) & out["area_m2"].notna()
    valid_area = out["area_m2"].where(out["area_valid"])
    out["sales_per_m2_current"] = safe_divide(out["net_sales_current"], valid_area)
    out["sales_per_m2_previous"] = safe_divide(out["net_sales_previous"], valid_area)
    out["sales_per_m2_yoy"] = pct_change(out["sales_per_m2_current"], out["sales_per_m2_previous"])

    # --- Decomposição multiplicativa (identidade exata em log) -------------
    out["contrib_footfall"] = log_ratio(out["footfall_current"], out["footfall_previous"])
    out["contrib_conversion"] = log_ratio(out["conversion_current"], out["conversion_previous"])
    out["contrib_avg_ticket"] = log_ratio(out["avg_ticket_current"], out["avg_ticket_previous"])
    out["contrib_total"] = log_ratio(out["net_sales_current"], out["net_sales_previous"])
    out["contrib_residual"] = out["contrib_total"] - out[list(CONTRIBUTION_COLUMNS)].sum(axis=1, min_count=1)

    ordered = [
        "store_id",
        "state",
        "region",
        "area_m2",
        "area_valid",
        "net_sales_current",
        "net_sales_previous",
        "net_sales_delta",
        "net_sales_yoy",
        "footfall_current",
        "footfall_previous",
        "footfall_delta",
        "footfall_yoy",
        "transactions_current",
        "transactions_previous",
        "transactions_delta",
        "transactions_yoy",
        "conversion_current",
        "conversion_previous",
        "conversion_yoy",
        "avg_ticket_current",
        "avg_ticket_previous",
        "avg_ticket_yoy",
        "sales_per_m2_current",
        "sales_per_m2_previous",
        "sales_per_m2_yoy",
        "contrib_footfall",
        "contrib_conversion",
        "contrib_avg_ticket",
        "contrib_total",
        "contrib_residual",
    ]
    return out.loc[:, ordered]
