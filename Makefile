.DEFAULT_GOAL := help
PY ?= python3
VENV := .venv
BIN := $(VENV)/bin

.PHONY: help install test lint run demo sample clean

help: ## show this help
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

install: ## create .venv and install pkgyard with dev extras
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -e '.[dev]'

test: ## run the offline test suite and ruff
	$(BIN)/ruff check .
	$(BIN)/pytest

lint: ## ruff only
	$(BIN)/ruff check .

sample: ## rebuild the sample package files into build-sample/
	$(PY) scripts/build_sample.py samples/hello-pkgyard --out build-sample

run: ## build the site and serve it at http://127.0.0.1:8000/
	$(BIN)/pkgyard serve

demo: ## build the index, list packages and pip-install the sample from the local index
	$(BIN)/pkgyard build-index --out site
	$(BIN)/pkgyard list
	rm -rf build/demo-target
	$(BIN)/pip install --no-deps --target build/demo-target --index-url file://$(CURDIR)/site/simple/ hello-pkgyard
	PYTHONPATH=build/demo-target $(PY) -m hello_pkgyard Pkgyard

clean: ## remove generated files
	rm -rf site build build-sample .pytest_cache .ruff_cache
