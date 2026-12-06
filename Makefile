# Atalhos do projeto. Funciona em Linux/macOS e Windows (PowerShell/Git Bash).
#
#   make install   cria .venv e instala o pacote + dependências de dev
#   make data      regenera o dataset anonimizado a partir de data/raw/
#   make run       roda o pipeline e gera build/ (Excel, MD, site, PPTX)
#   make test      roda a suíte de testes
#   make lint      checa estilo e formatação
#   make format    corrige estilo e formatação
#   make clean     remove artefatos gerados

PY ?= python
VENV ?= .venv

ifeq ($(OS),Windows_NT)
BIN := $(VENV)/Scripts
else
BIN := $(VENV)/bin
endif

.PHONY: install data run open test lint format clean

install:
	$(PY) -m venv $(VENV)
	$(BIN)/python -m pip install --upgrade pip
	$(BIN)/python -m pip install -e ".[dev]"

data:
	$(BIN)/retail-growth anonymize --input data/raw/retail_case_raw.xlsx

run:
	$(BIN)/retail-growth analyze

open:
	$(BIN)/python -c "import webbrowser, pathlib; webbrowser.open(pathlib.Path('build/report/index.html').resolve().as_uri())"

test:
	$(BIN)/python -m pytest

lint:
	$(BIN)/python -m ruff check src tests scripts
	$(BIN)/python -m ruff format --check src tests scripts

format:
	$(BIN)/python -m ruff format src tests scripts
	$(BIN)/python -m ruff check --fix src tests scripts

clean:
	$(BIN)/python -c "import shutil; [shutil.rmtree(p, ignore_errors=True) for p in ('build', '.pytest_cache', '.ruff_cache', 'htmlcov', '.coverage')]"
