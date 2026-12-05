# ADR 0001 — Pacote instalável com CLI única

**Status:** aceito · **Data:** 2026-12

## Contexto

A análise começou como três scripts soltos na raiz (`analyze.py`, `build_html.py`,
`export_pptx.py`), cada um com seu próprio `argparse`, constantes duplicadas e
caminhos relativos. Para publicar como portfólio, precisava ser executável por
terceiros sem instrução oral.

## Decisão

Reorganizar em um pacote `src/retail_growth/` instalável (`pip install -e .`), com
uma CLI única (`retail-growth`) contendo três subcomandos: `anonymize`, `qa` e
`analyze`. A lógica de apresentação fica em `reporting/` e os templates dentro do
próprio pacote (package data).

## Alternativas consideradas

- **Manter scripts + Makefile.** Menos trabalho, mas sem importabilidade, sem
  testabilidade e com caminhos frágeis.
- **Notebook único.** Ótimo para explorar, ruim para reproduzir e testar.
- **Aplicação web (Streamlit/FastAPI).** Adiciona infraestrutura e desloca o foco
  da análise para o deploy.

## Consequências

- `pip install -e .` funciona em máquina limpa; o `console_script` é o contrato.
- Testes importam módulos, não subprocessos (exceto o teste end-to-end).
- Os templates entram no wheel via `[tool.setuptools.package-data]`.
- Custo: mais arquivos. Aceito — o repositório passa a se explicar pela estrutura.
