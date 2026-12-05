"""Anonimização reproduzível do dataset para publicação.

O extrato bruto tem duas características que não devem ir para o GitHub: a
identidade do varejista e a possibilidade de casar loja a loja com números
reais de faturamento.

A estratégia aqui é **preservar a estrutura estatística e destruir o
casamento**:

* IDs viram pseudoidentificadores determinísticos (``SP014``), atribuídos por
  hash — a ordem original não vaza.
* Cada loja recebe um fator multiplicativo lognormal **compartilhado entre os
  dois períodos**, então o YoY de cada loja é preservado exatamente.
* Um ruído independente por campo (vendas, fluxo, tickets, área) quebra a
  correspondência exata com os valores originais.

O resultado vem com um ``utility report`` (correlação de posto, diferença de
YoY, sobreposição de top-20) provando que a análise continua válida no dataset
publicado.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

DEFAULT_SEED = 42

#: Campos que recebem o fator compartilhado da loja + ruído próprio do campo.
NOISED_FIELDS: dict[str, tuple[str, ...]] = {
    "sales": ("net_sales_current", "net_sales_previous"),
    "footfall": ("footfall_current", "footfall_previous"),
    "transactions": ("transactions_current", "transactions_previous"),
}

#: Campos de contagem: voltam a inteiros após o ruído.
COUNTER_FIELDS: tuple[str, ...] = (
    "footfall_current",
    "footfall_previous",
    "transactions_current",
    "transactions_previous",
)

#: Termos que denunciam a origem do dado e são removidos de textos versionados.
SENSITIVE_TERMS: tuple[str, ...] = ("C&A", "C & A", "CEA", "CASE_ANL_PL")


@dataclass
class DeidentificationResult:
    """Dataset anonimizado + evidência de utilidade."""

    frame: pd.DataFrame
    utility: dict[str, float] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


def _hash_key(store_id: str, seed: int) -> str:
    return hashlib.sha256(f"{seed}:{store_id}".encode()).hexdigest()


def pseudonymize_stores(frame: pd.DataFrame, *, seed: int = DEFAULT_SEED) -> pd.Series:
    """Gera IDs ``UF-000`` determinísticos, sem relação com o código original."""
    hashed = pd.Series([_hash_key(str(value), seed) for value in frame["store_id"]], index=frame.index)
    ordered = frame.assign(_hash=hashed).sort_values(["state", "_hash"], kind="stable").copy()
    ordered["_seq"] = ordered.groupby("state").cumcount() + 1
    # Sem separador de propósito: reduz a chance de colidir com um esquema de
    # código já existente na base de origem (ex.: "SP-001").
    pseudonyms = ordered["state"].astype(str) + ordered["_seq"].map(lambda n: f"{n:03d}")
    mapping = pd.Series(pseudonyms.to_numpy(), index=ordered.index)
    return mapping.reindex(frame.index)


def add_noise(
    frame: pd.DataFrame,
    *,
    seed: int = DEFAULT_SEED,
    sigma_store: float = 0.02,
    sigma_field: float = 0.01,
    sigma_area: float = 0.015,
) -> tuple[pd.DataFrame, dict[str, float]]:
    """Aplica ruído multiplicativo preservando o YoY de cada loja."""
    rng = np.random.default_rng(seed)
    n_rows = len(frame)
    store_factor = np.exp(rng.normal(0.0, sigma_store, size=n_rows))

    out = frame.copy()
    for _field_name, columns in NOISED_FIELDS.items():
        field_factor = np.exp(rng.normal(0.0, sigma_field, size=n_rows))
        combined = store_factor * field_factor
        for column in columns:
            out[column] = frame[column].to_numpy(dtype="float64") * combined

    for column in COUNTER_FIELDS:
        out[column] = out[column].round().astype("int64")

    for column in ("net_sales_current", "net_sales_previous"):
        out[column] = out[column].round(2)

    valid_area = frame["area_m2"].gt(0).to_numpy()
    area_factor = np.exp(rng.normal(0.0, sigma_area, size=n_rows))
    noisy_area = frame["area_m2"].to_numpy(dtype="float64") * area_factor
    out["area_m2"] = np.where(valid_area, noisy_area, frame["area_m2"].to_numpy()).round(2)

    return out, {
        "sigma_store": sigma_store,
        "sigma_field": sigma_field,
        "sigma_area": sigma_area,
    }


def _yoy(current: pd.Series, previous: pd.Series) -> pd.Series:
    denominator = previous.replace(0, np.nan)
    return current / denominator - 1.0


def utility_report(original: pd.DataFrame, masked: pd.DataFrame, *, top_n: int = 20) -> dict[str, float]:
    """Mede o quanto a análise muda entre o dataset original e o publicado.

    As linhas mantêm a mesma ordem, então a comparação é elemento a elemento.
    Valores próximos de 1 (correlação) e de 0 (diferença) indicam que as
    conclusões são as mesmas.
    """
    if len(original) != len(masked):
        raise ValueError("Os datasets precisam ter o mesmo número de linhas.")

    sales_corr = float(original["net_sales_current"].corr(masked["net_sales_current"], method="spearman"))
    original_m2 = original["net_sales_current"] / original["area_m2"].where(original["area_m2"] > 0)
    masked_m2 = masked["net_sales_current"] / masked["area_m2"].where(masked["area_m2"] > 0)
    productivity_corr = float(original_m2.corr(masked_m2, method="spearman"))

    yoy_original = _yoy(original["net_sales_current"], original["net_sales_previous"])
    yoy_masked = _yoy(masked["net_sales_current"], masked["net_sales_previous"])
    yoy_diff = float((yoy_original - yoy_masked).abs().max())

    original_top = set(original["net_sales_current"].nlargest(min(top_n, len(original))).index)
    masked_top = set(masked["net_sales_current"].nlargest(min(top_n, len(masked))).index)
    top_overlap = len(original_top & masked_top) / max(1, min(top_n, len(original)))

    original_total = float(original["net_sales_current"].sum())
    masked_total = float(masked["net_sales_current"].sum())

    return {
        "spearman_sales": sales_corr,
        "spearman_productivity": productivity_corr,
        "max_abs_yoy_diff": yoy_diff,
        "top_overlap": top_overlap,
        "total_sales_ratio": masked_total / original_total if original_total else float("nan"),
        "rows": float(len(original)),
    }


def deidentify(
    frame: pd.DataFrame,
    *,
    seed: int = DEFAULT_SEED,
    sigma_store: float = 0.02,
    sigma_field: float = 0.01,
    sigma_area: float = 0.015,
) -> DeidentificationResult:
    """Pipeline completo: pseudonimização -> ruído -> evidência de utilidade."""
    masked = frame.copy()
    masked["store_id"] = pseudonymize_stores(frame, seed=seed)
    masked, noise_parameters = add_noise(
        masked,
        seed=seed,
        sigma_store=sigma_store,
        sigma_field=sigma_field,
        sigma_area=sigma_area,
    )

    original_ids = set(frame["store_id"])
    mapping = dict(zip(frame["store_id"], masked["store_id"], strict=True))
    # Um pseudônimo pode coincidir com o próprio código (caso o dado já venha no
    # formato UF-000). O problema é apontar para o código de *outra* loja.
    leaked = sorted(
        pseudonym
        for original, pseudonym in mapping.items()
        if pseudonym in original_ids and pseudonym != original
    )
    if leaked:  # pragma: no cover - salvaguarda
        raise ValueError(f"Pseudoidentificadores colidiram com códigos de outras lojas: {leaked}")

    utility = utility_report(frame, masked)
    return DeidentificationResult(
        frame=masked,
        utility=utility,
        metadata={
            "method": "pseudonym_hash + shared_store_factor + per_field_noise",
            "seed": seed,
            **noise_parameters,
            "rows": len(masked),
            "stores": int(masked["store_id"].nunique()),
        },
    )
