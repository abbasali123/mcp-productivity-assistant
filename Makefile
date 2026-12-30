.PHONY: install seed test lint run web brief

install:
	uv venv --python 3.12 && uv pip install -e ".[dev]" && cd frontend && npm ci
seed:
	.venv/bin/assistant seed
test:
	.venv/bin/pytest -q && cd frontend && npm test
lint:
	.venv/bin/ruff check . && .venv/bin/ruff format --check . && cd frontend && npm run typecheck
run:
	.venv/bin/assistant serve
web:
	cd frontend && npm run dev
brief:
	.venv/bin/assistant brief
