"""Contrato de dados: colunas canônicas, aliases e validação de esquema.

O pipeline inteiro fala um vocabulário único em inglês (``net_sales_current``,
``footfall_previous``...). Arquivos de entrada em português — como o extrato
original ``Sale $ Act`` / ``Fluxo LY`` — são traduzidos na borda por
:func:`normalize_columns`, então nenhuma etapa analítica precisa saber de onde
o dado veio.

Adicionar uma nova fonte é adicionar um alias aqui.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

#: UFs válidas (27). Usado pelo check de cobertura em :mod:`retail_growth.quality`.
VALID_STATES: frozenset[str] = frozenset(
    {
        "AC",
        "AL",
        "AM",
        "AP",
        "BA",
        "CE",
        "DF",
        "ES",
        "GO",
        "MA",
        "MG",
        "MS",
        "MT",
        "PA",
        "PB",
        "PE",
        "PI",
        "PR",
        "RJ",
        "RN",
        "RO",
        "RR",
        "RS",
        "SC",
        "SE",
        "SP",
        "TO",
    }
)


@dataclass(frozen=True, slots=True)
class ColumnSpec:
    """Metadados de uma coluna canônica (também alimentam o dicionário de dados)."""

    name: str
    label: str
    kind: str  # "id" | "category" | "area" | "measure"
    unit: str
    description: str


COLUMNS: tuple[ColumnSpec, ...] = (
    ColumnSpec("store_id", "Loja", "id", "-", "Código único da loja"),
    ColumnSpec("state", "UF", "category", "-", "Unidade federativa (sigla)"),
    ColumnSpec("region", "Região", "category", "-", "Região geográfica"),
    ColumnSpec(
        "area_m2",
        "Área de vendas (SV)",
        "area",
        "m²",
        "Área de piso de vendas usada como denominador da produtividade",
    ),
    ColumnSpec("net_sales_current", "Vendas Act", "measure", "R$", "Venda líquida no período atual"),
    ColumnSpec(
        "net_sales_previous", "Vendas LY", "measure", "R$", "Venda líquida no mesmo período do ano anterior"
    ),
    ColumnSpec(
        "footfall_current", "Fluxo Act", "measure", "pessoas", "Pessoas que entraram na loja no período atual"
    ),
    ColumnSpec(
        "footfall_previous", "Fluxo LY", "measure", "pessoas", "Pessoas que entraram na loja no ano anterior"
    ),
    ColumnSpec(
        "transactions_current", "Tickets Act", "measure", "cupons", "Transações concluídas no período atual"
    ),
    ColumnSpec(
        "transactions_previous", "Tickets LY", "measure", "cupons", "Transações concluídas no ano anterior"
    ),
)

COLUMN_SPECS: dict[str, ColumnSpec] = {spec.name: spec for spec in COLUMNS}

#: Colunas obrigatórias para executar a análise.
REQUIRED_COLUMNS: tuple[str, ...] = tuple(spec.name for spec in COLUMNS)

#: Colunas numéricas convertidas com ``pd.to_numeric``.
NUMERIC_COLUMNS: tuple[str, ...] = (
    "area_m2",
    "net_sales_current",
    "net_sales_previous",
    "footfall_current",
    "footfall_previous",
    "transactions_current",
    "transactions_previous",
)

#: Denominadores/medidas que não podem ser negativos.
NON_NEGATIVE_COLUMNS: tuple[str, ...] = tuple(c for c in NUMERIC_COLUMNS if c != "area_m2")

#: Aliases aceitos -> nome canônico. As chaves já estão normalizadas.
ALIASES: dict[str, str] = {
    # identificação
    "id": "store_id",
    "loja": "store_id",
    "cod_loja": "store_id",
    "codigo_loja": "store_id",
    "store": "store_id",
    "store_code": "store_id",
    "storeid": "store_id",
    # geografia
    "uf": "state",
    "estado": "state",
    "sigla_uf": "state",
    "uf_sigla": "state",
    "regiao": "region",
    "macroregiao": "region",
    # área
    "area": "area_m2",
    "m2": "area_m2",
    "area_m2": "area_m2",
    "sv": "area_m2",
    "sv_cea": "area_m2",
    "sales_area": "area_m2",
    "sales_area_m2": "area_m2",
    "area_vendas": "area_m2",
    # vendas
    "sale_act": "net_sales_current",
    "sale_current": "net_sales_current",
    "sales_act": "net_sales_current",
    "net_sales_act": "net_sales_current",
    "net_sales_current": "net_sales_current",
    "receita_act": "net_sales_current",
    "vendas_act": "net_sales_current",
    "sale_ly": "net_sales_previous",
    "sale_previous": "net_sales_previous",
    "sales_ly": "net_sales_previous",
    "net_sales_ly": "net_sales_previous",
    "net_sales_previous": "net_sales_previous",
    "receita_ly": "net_sales_previous",
    "vendas_ly": "net_sales_previous",
    # fluxo
    "fluxo_act": "footfall_current",
    "fluxo_atual": "footfall_current",
    "footfall_act": "footfall_current",
    "footfall_current": "footfall_current",
    "traffic_act": "footfall_current",
    "fluxo_ly": "footfall_previous",
    "fluxo_anterior": "footfall_previous",
    "footfall_ly": "footfall_previous",
    "footfall_previous": "footfall_previous",
    "traffic_ly": "footfall_previous",
    # tickets
    "tickets_act": "transactions_current",
    "tickets_atual": "transactions_current",
    "transactions_act": "transactions_current",
    "transactions_current": "transactions_current",
    "cupons_act": "transactions_current",
    "tickets_ly": "transactions_previous",
    "tickets_anterior": "transactions_previous",
    "transactions_ly": "transactions_previous",
    "transactions_previous": "transactions_previous",
    "cupons_ly": "transactions_previous",
}


class SchemaError(ValueError):
    """Erro de contrato de dados (colunas ausentes ou renomeação ambígua)."""


def normalize_header(raw: object) -> str:
    """Converte um cabeçalho cru em ``snake_case`` ASCII.

    >>> normalize_header("Sale $ Act")
    'sale_act'
    >>> normalize_header(" SV_CEA ")
    'sv_cea'
    """
    text = str(raw).strip().lower().replace("$", " ")
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return text.strip("_")


def normalize_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, str]]:
    """Renomeia colunas para o vocabulário canônico.

    Retorna o DataFrame renomeado e o mapa ``original -> canônico`` usado
    (registrado no relatório para rastreabilidade).
    """
    rename: dict[str, str] = {}
    for original in df.columns:
        key = normalize_header(original)
        canonical = ALIASES.get(key, key)
        rename[original] = canonical

    renamed = list(rename.values())
    duplicated = {c for c in renamed if renamed.count(c) > 1}
    if duplicated:
        raise SchemaError(f"Colunas duplicadas após normalização: {sorted(duplicated)}")

    out = df.rename(columns=rename)
    return out, {str(k): v for k, v in rename.items()}


def missing_columns(df: pd.DataFrame) -> list[str]:
    """Colunas obrigatórias ausentes no DataFrame."""
    return [c for c in REQUIRED_COLUMNS if c not in df.columns]


def validate_schema(df: pd.DataFrame) -> None:
    """Garante que o contrato mínimo está satisfeito.

    Levanta :class:`SchemaError` listando **todas** as colunas ausentes de uma
    vez, em vez de falhar na primeira.
    """
    missing = missing_columns(df)
    if missing:
        labels = ", ".join(f"`{c}`" for c in missing)
        raise SchemaError(
            f"Colunas obrigatórias ausentes: {labels}. "
            f"Esperado: {', '.join(REQUIRED_COLUMNS)} (aliases em schema.ALIASES)."
        )
