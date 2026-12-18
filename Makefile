.PHONY: install lint format test test-integration up down ui eval-validate eval-ragas eval-refusal eval-experiments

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

EXPERIMENT_EXTRAS = $(if $(filter --dry-run,$(ARGS)),,--extra rerank $(if $(filter --faithfulness,$(ARGS)),--extra eval))

eval-experiments:
	uv run $(EXPERIMENT_EXTRAS) python -m eval.run_experiments $(ARGS)

ui:
	uv run --extra ui python -m app.ui

up:
	$(COMPOSE) up -d

down:
	$(COMPOSE) down

.PHONY: load-test
load-test:
	@run_dir=$$(mktemp -d "$${TMPDIR:-/tmp}/investdocs-load.XXXXXX") || exit $$?; \
	printf 'Artefatos da carga em %s\n' "$$run_dir"; \
	load_status=0; \
	uv run --extra load locust -f eval/load/locustfile.py --headless \
		--host "$(or $(LOAD_HOST),http://127.0.0.1:8000)" -u 5 -r 5 \
		--request-limit 200 --trace-file "$$run_dir/traces.json" \
		--json-file "$$run_dir/stats" || load_status=$$?; \
	if [ -f "$$run_dir/traces.json" ] && [ -f "$$run_dir/stats.json" ]; then \
		uv run python -m eval.load.report --trace-file "$$run_dir/traces.json" \
			--stats-file "$$run_dir/stats.json" || exit $$?; \
	fi; \
	exit $$load_status
