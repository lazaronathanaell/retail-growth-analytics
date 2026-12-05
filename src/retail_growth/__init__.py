"""Retail Growth Analytics — diagnóstico e triangulação de potencial de crescimento.

Pacote de análise para uma rede varejista nacional: mede performance YoY,
produtividade por m², atribui drivers e triangula o potencial de crescimento
por UF/região a partir de três lentes independentes (momento, folga de
produtividade e risco).
"""

from __future__ import annotations

from retail_growth.config import AnalysisConfig, load_config

__all__ = ["AnalysisConfig", "__version__", "load_config"]

__version__ = "1.0.0"
