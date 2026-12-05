"""Ferramentas estatísticas: bootstrap, encolhimento bayesiano, testes e pesos.

A regra aqui é **não deixar amostra pequena falar mais alto do que amostra
grande**. UFs com 1 ou 2 lojas têm médias instáveis; sem tratamento, elas
dominariam rankings e virariam "oportunidade" sem base.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

#: Constante de consistência da MAD para distribuição normal.
_MAD_TO_SIGMA = 1.4826


def percentile_rank(values: pd.Series) -> pd.Series:
    """Posição percentual (0 a 100) com tratamento de empates.

    O menor valor vira ``0`` e o maior ``100`` (escala de ``n-1`` intervalos),
    o que mantém a leitura intuitiva em recortes pequenos.
    """
    numeric = pd.to_numeric(values, errors="coerce")
    valid = numeric.dropna()
    out = pd.Series(np.nan, index=numeric.index, dtype="float64")
    if valid.empty:
        return out
    if len(valid) == 1:
        out.loc[valid.index] = 50.0
        return out
    ranks = valid.rank(method="average") - 1.0
    out.loc[valid.index] = ranks / (len(valid) - 1.0) * 100.0
    return out


def robust_z(values: pd.Series) -> pd.Series:
    """Z-score robusto (mediana/MAD), resistente a outliers."""
    numeric = pd.to_numeric(values, errors="coerce")
    median = numeric.median(skipna=True)
    mad = (numeric - median).abs().median(skipna=True)
    scale = mad * _MAD_TO_SIGMA
    if not np.isfinite(scale) or scale == 0:
        scale = numeric.std(ddof=1)
    if not np.isfinite(scale) or scale == 0:
        return pd.Series(0.0, index=numeric.index)
    return (numeric - median) / scale


def bootstrap_ratio_ci(
    current: np.ndarray,
    previous: np.ndarray,
    *,
    n_boot: int = 2000,
    seed: int = 42,
    alpha: float = 0.05,
) -> dict[str, float]:
    """Intervalo de confiança (percentil) para a variação agregada ``sum/sum - 1``.

    Reamostra **lojas** com reposição — não as métricas — porque a unidade de
    incerteza é a loja. Determinístico para uma dada ``seed``, então o relatório
    é reprodutível.
    """
    cur = np.asarray(current, dtype="float64")
    prev = np.asarray(previous, dtype="float64")
    if cur.size == 0 or cur.size != prev.size:
        return {"point": float("nan"), "low": float("nan"), "high": float("nan")}

    denominator = prev.sum()
    point = float(cur.sum() / denominator - 1.0) if denominator else float("nan")

    rng = np.random.default_rng(seed)
    picks = rng.integers(0, cur.size, size=(n_boot, cur.size))
    boot_denominator = prev[picks].sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratios = np.where(boot_denominator > 0, cur[picks].sum(axis=1) / boot_denominator - 1.0, np.nan)
    ratios = ratios[np.isfinite(ratios)]
    if ratios.size == 0:
        return {"point": point, "low": float("nan"), "high": float("nan")}

    low, high = np.quantile(ratios, [alpha / 2.0, 1.0 - alpha / 2.0])
    return {"point": point, "low": float(low), "high": float(high)}


def shrink_toward(
    estimate: pd.Series,
    sample_size: pd.Series,
    prior: float,
    k: float,
) -> pd.Series:
    """Encolhimento empírico: ``w = n/(n+k)`` aplicado à estimativa local.

    Com ``n`` pequeno, o valor é puxado para o prior global (comportamento
    bayesiano normal-normal). ``k`` é interpretado como "quantas lojas são
    necessárias para confiar metade no dado local".
    """
    if k < 0:
        raise ValueError("k deve ser não negativo.")
    weights = sample_size.astype("float64") / (sample_size.astype("float64") + k)
    return weights * estimate + (1.0 - weights) * prior


def kruskal_h(groups: dict[str, pd.Series]) -> dict[str, float]:
    """Teste de Kruskal-Wallis entre recortes (não paramétrico, uma via).

    Retorna ``{"statistic", "pvalue", "groups"}``; com menos de 2 grupos
    retorna ``NaN``. O teste responde: *as diferenças entre grupos são maiores
    do que o ruído interno deles?*
    """
    clean = {name: values.dropna().to_numpy() for name, values in groups.items()}
    clean = {name: values for name, values in clean.items() if values.size > 0}
    if len(clean) < 2:
        return {"statistic": float("nan"), "pvalue": float("nan"), "groups": len(clean)}

    from scipy.stats import kruskal  # import tardio: dependência opcional

    try:
        result = kruskal(*clean.values())
    except ValueError:
        return {"statistic": float("nan"), "pvalue": float("nan"), "groups": len(clean)}
    return {
        "statistic": float(result.statistic),
        "pvalue": float(result.pvalue),
        "groups": len(clean),
    }


def entropy_weights(matrix: pd.DataFrame) -> np.ndarray:
    """Pesos objetivos por entropia (mais dispersão -> mais informação -> mais peso).

    Serve como contraponto "data-driven" aos pesos definidos por julgamento, e é
    uma das réguas da análise de sensibilidade do potencial de crescimento.
    """
    values = matrix.to_numpy(dtype="float64")
    if values.size == 0:
        return np.array([])

    minimum = values.min(axis=0)
    span = values.max(axis=0) - minimum
    span[span == 0] = 1.0
    normalized = (values - minimum) / span
    normalized = normalized + 1e-12

    column_sums = normalized.sum(axis=0)
    proportions = normalized / column_sums
    n_rows = normalized.shape[0]
    entropy = (
        -np.sum(proportions * np.log(proportions), axis=0) / math.log(n_rows)
        if n_rows > 1
        else np.zeros(values.shape[1])
    )
    divergence = 1.0 - entropy
    total = divergence.sum()
    if total <= 0:
        return np.full(values.shape[1], 1.0 / values.shape[1])
    return divergence / total
