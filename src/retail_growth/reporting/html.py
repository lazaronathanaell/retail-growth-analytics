"""Geração do site estático do relatório (4 páginas) via Jinja2.

O site é autocontido: ``data.js`` + assets locais, sem CDN e sem servidor. Abre
com duplo clique e funciona offline — requisito para um portfólio que será
avaliado em máquina de terceiros.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from retail_growth.io import sanitize_json, write_json

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"


@dataclass(frozen=True, slots=True)
class PageSpec:
    """Uma página do site: arquivo final, rótulo de navegação e template."""

    filename: str
    label: str
    template: str
    key: str


PAGES: tuple[PageSpec, ...] = (
    PageSpec("index.html", "1) Visão geral", "index.html.j2", "overview"),
    PageSpec("produtividade.html", "2) Venda/m²", "produtividade.html.j2", "productivity"),
    PageSpec("acoes.html", "3) Ações", "acoes.html.j2", "actions"),
    PageSpec("potencial.html", "4) Potencial", "potencial.html.j2", "potential"),
)


def _environment() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(("html", "xml")),
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )


def write_site(data: dict, insights: dict[str, list[str]], outdir: Path) -> list[Path]:
    """Renderiza as quatro páginas, o payload e os assets."""
    outdir.mkdir(parents=True, exist_ok=True)

    assets_source = TEMPLATES_DIR / "assets"
    if assets_source.is_dir():
        shutil.copytree(assets_source, outdir / "assets", dirs_exist_ok=True)

    sanitized = sanitize_json(data)
    write_json(outdir / "data.json", sanitized)
    payload = json.dumps(sanitized, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    (outdir / "data.js").write_text(f"window.__RETAIL_GROWTH__ = {payload};\n", encoding="utf-8")

    env = _environment()
    written: list[Path] = []
    for page in PAGES:
        template = env.get_template(page.template)
        html = template.render(
            meta=data["meta"],
            insights=insights,
            quality=data["quality"],
            pages=PAGES,
            active=page.filename,
        )
        target = outdir / page.filename
        target.write_text(html, encoding="utf-8")
        written.append(target)
    return written
