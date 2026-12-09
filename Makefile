.PHONY: all seed build test query clean

all: test

seed:
	python3 seed.py

build: seed
	python3 build.py

test: seed
	python3 -m pytest

query: build
	python3 build.py --query all

clean:
	rm -rf data ledger.duckdb .pytest_cache __pycache__ tests/__pycache__
