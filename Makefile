# Glossolalia developer entry points (Linux/macOS).
# Windows users: use build.bat at the repository root.

PYTHON ?= python3
VENV ?= .venv
VENV_PY := $(VENV)/bin/python
PYTHONPATH := src:vendor/core/pylib:vendor/core/generated

.DEFAULT_GOAL := help

.PHONY: help venv install run compile build build-linux clean

help: ## Show this help
	@echo "Glossolalia"
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "First run: make install && make run"

venv: ## Create the virtual environment
	$(PYTHON) -m venv $(VENV)

install: venv ## Install runtime dependencies
	$(VENV_PY) -m pip install --upgrade pip
	$(VENV_PY) -m pip install -r requirements.txt

run: ## Run from the source tree
	./scripts/run.sh

compile: ## Byte-compile the Python sources
	PYTHONPATH=$(PYTHONPATH) $(VENV_PY) -m compileall -q src scripts

build: ## Build the platform package (delegates to ./build.sh)
	./build.sh

build-linux: ## Build the Linux bundle and .deb directly
	$(VENV_PY) scripts/build_linux.py

clean: ## Remove build outputs and generated metadata
	rm -rf build dist .ruff_cache
	rm -f src/glossolalia/_buildinfo.py
