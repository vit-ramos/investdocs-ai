.PHONY: install lint format test test-integration up down ui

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

ui:
	uv run --extra ui python -m app.ui

up:
	$(COMPOSE) up -d

down:
	$(COMPOSE) down
