"""Agregações por recorte (UF, região, rede).

Regra de ouro: **somar antes de dividir**. Métricas de razão (conversão, ticket
médio, venda/m²) são recalculadas a partir das somas do grupo, e não como média
das razões das lojas — que daria peso igual a lojas de tamanhos diferentes.
"""

from __future__ import annotations

from typing import Final

import pandas as pd

from retail_growth.metrics import pct_change, safe_divide

#: Colunas medidas que podem ser somadas dentro de um recorte.
ADDITIVE_COLUMNS: Final[tuple[str, ...]] = (
    "area_m2",
    "net_sales_current",
    "net_sales_previous",
    "footfall_current",
    "footfall_previous",
    "transactions_current",
    "transactions_previous",
)

#: Métricas derivadas recalculadas depois da soma.
DERIVED_COLUMNS: Final[tuple[str, ...]] = (
    "net_sales_delta",
    "net_sales_yoy",
    "footfall_yoy",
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
)


def _derive(sums: pd.DataFrame) -> pd.DataFrame:
    """Recalcula as métricas de razão a partir das somas de um recorte."""
    out = sums.copy()
    out["net_sales_delta"] = out["net_sales_current"] - out["net_sales_previous"]
    out["net_sales_yoy"] = pct_change(out["net_sales_current"], out["net_sales_previous"])
    out["footfall_yoy"] = pct_change(out["footfall_current"], out["footfall_previous"])
    out["transactions_yoy"] = pct_change(out["transactions_current"], out["transactions_previous"])
    out["conversion_current"] = safe_divide(out["transactions_current"], out["footfall_current"])
    out["conversion_previous"] = safe_divide(out["transactions_previous"], out["footfall_previous"])
    out["conversion_yoy"] = pct_change(out["conversion_current"], out["conversion_previous"])
    out["avg_ticket_current"] = safe_divide(out["net_sales_current"], out["transactions_current"])
    out["avg_ticket_previous"] = safe_divide(out["net_sales_previous"], out["transactions_previous"])
    out["avg_ticket_yoy"] = pct_change(out["avg_ticket_current"], out["avg_ticket_previous"])
    out["sales_per_m2_current"] = safe_divide(out["net_sales_current"], out["area_m2"])
    out["sales_per_m2_previous"] = safe_divide(out["net_sales_previous"], out["area_m2"])
    out["sales_per_m2_yoy"] = pct_change(out["sales_per_m2_current"], out["sales_per_m2_previous"])
    return out


def summarize(
    frame: pd.DataFrame, by: str | list[str], *, sort_by: str = "net_sales_current"
) -> pd.DataFrame:
    """Agrega a base de lojas em um recorte e recalcula todas as razões.

    Parameters
    ----------
    frame:
        Base já com as métricas por loja.
    by:
        Coluna (ou lista) de recorte: ``"state"``, ``"region"`` ou
        ``["state", "region"]``.
    sort_by:
        Coluna usada para ordenar o resultado (descendente).
    """
    group_keys = [by] if isinstance(by, str) else list(by)

    aggregated = (
        frame.groupby(group_keys, dropna=False)
        .agg(
            stores=("store_id", "count"),
            **{column: (column, "sum") for column in ADDITIVE_COLUMNS},
        )
        .reset_index()
    )
    # Área sem nenhum valor válido no recorte deve ser NaN, não 0.
    aggregated["area_m2"] = aggregated["area_m2"].where(aggregated["area_m2"] > 0)

    derived = _derive(aggregated)

    # Reordena: chaves do recorte, contagem, depois medidas e derivadas.
    ordered = group_keys + ["stores"] + list(ADDITIVE_COLUMNS) + list(DERIVED_COLUMNS)
    derived = derived.loc[:, [c for c in ordered if c in derived.columns]]

    if sort_by in derived.columns:
        derived = derived.sort_values(sort_by, ascending=False, na_position="last")
    return derived.reset_index(drop=True)


def totals(frame: pd.DataFrame) -> dict[str, float]:
    """Consolida a rede inteira em um dicionário de KPIs."""
    sums = frame[list(ADDITIVE_COLUMNS)].sum(min_count=1).to_frame().T
    sums["area_m2"] = sums["area_m2"].where(sums["area_m2"] > 0)
    derived = _derive(sums)
    row = derived.iloc[0]

    payload = {column: float(row[column]) for column in ADDITIVE_COLUMNS + DERIVED_COLUMNS}
    payload["stores"] = int(frame["store_id"].nunique())
    payload["sales_per_m2_yoy_delta"] = payload["sales_per_m2_current"] - payload["sales_per_m2_previous"]
    return payload
