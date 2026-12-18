.PHONY: install lint format test test-integration up down ui eval-validate eval-ragas eval-refusal

COMPOSE = docker compose -f infra/docker-compose.yml

install:
	uv sync

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff check --fix .
	uv run ruff format .

test:
	uv run pytest

test-integration:
	uv run pytest -m integration

eval-validate:
	uv run python -m eval.validate_dataset $(ARGS)

eval-ragas:
	uv run --extra eval python -m eval.ragas_eval $(ARGS)

eval-refusal:
	uv run python -m eval.refusal_eval $(ARGS)

ui:
	uv run --extra ui python -m app.ui

up:
	$(COMPOSE) up -d

down:
	$(COMPOSE) down
