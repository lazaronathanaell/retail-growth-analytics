"""Camada de apresentação: Excel, Markdown, HTML e PowerPoint."""

from __future__ import annotations

from retail_growth.reporting.dataset import build_report_data
from retail_growth.reporting.insights import build_insights

__all__ = ["build_insights", "build_report_data"]
