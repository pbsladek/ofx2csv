.PHONY: check sync lint format typecheck test coverage build test-wheel

check: lint typecheck coverage

sync:
	uv sync --locked

lint:
	uv run --locked ruff check src tests scripts
	uv run --locked ruff format --check src tests scripts

format:
	uv run --locked ruff format src tests scripts

typecheck:
	uv run --locked mypy

test:
	uv run --locked pytest -W error

coverage:
	uv run --locked coverage erase
	uv run --locked coverage run -m pytest -W error
	uv run --locked coverage combine
	uv run --locked coverage report

build:
	uv lock --check
	uv build --no-sources
	uv run --locked python scripts/check_dist.py

test-wheel:
	uv run --locked python scripts/check_dist.py
	UV_PROJECT_ENVIRONMENT=build/wheel-env uv sync --locked --no-install-project
	uv pip install --python build/wheel-env/bin/python --reinstall --no-deps dist/*.whl
	UV_PROJECT_ENVIRONMENT=build/wheel-env uv run --no-sync python -I -m pytest -W error
