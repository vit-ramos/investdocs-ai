"""Exercise POST /ask with a fixed request budget and export its trace IDs."""

import json
from datetime import UTC, datetime
from itertools import cycle
from pathlib import Path

import gevent
from locust import HttpUser, between, events, task
from locust.env import Environment
from locust.runners import LocalRunner

DATASETS_DIR = Path(__file__).resolve().parents[1] / "datasets"
FALLBACK_QUESTIONS = (
    "Qual é a taxa de administração do Trend DI?",
    "Qual é o prazo de resgate do Itaú Privilege DI?",
    "Qual é o benchmark do Verde FIC FIM?",
    "Qual é a política de investimento do Dynamo Cougar?",
)


def load_questions(directory: Path) -> tuple[str, ...]:
    """Read the first available dataset with questions."""
    for filename in ("golden.jsonl", "golden.example.jsonl"):
        path = directory / filename
        if not path.is_file():
            continue
        questions = []
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                question = json.loads(line)["question"]
                if not isinstance(question, str) or not 1 <= len(question.strip()) <= 1000:
                    raise ValueError
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f"Pergunta inválida em {path}, linha {line_number}.") from exc
            questions.append(question.strip())
        if questions:
            return tuple(questions)
    return FALLBACK_QUESTIONS


class LoadRun:
    def __init__(self, limit: int, questions: tuple[str, ...]) -> None:
        self.limit = limit
        self.questions = cycle(questions)
        self.started_at = datetime.now(UTC)
        self.started = 0
        self.completed = 0
        self.trace_ids: list[str] = []


@events.init_command_line_parser.add_listener
def add_options(parser):
    parser.add_argument("--request-limit", type=int, default=200, help="Total de requisições.")
    parser.add_argument(
        "--trace-file",
        type=Path,
        default=Path("eval/results/load_traces.json"),
        help="Arquivo JSON com o intervalo da execução e os trace IDs.",
    )


@events.init.add_listener
def configure_run(environment: Environment, **kwargs) -> None:
    options = environment.parsed_options
    if not isinstance(environment.runner, LocalRunner) or not options.headless:
        raise SystemExit("Execute a carga em modo local com a opção --headless.")
    if options.request_limit < 1:
        raise SystemExit("Use --request-limit com um número maior que zero.")
    try:
        options.questions = load_questions(DATASETS_DIR)
        options.trace_file.parent.mkdir(parents=True, exist_ok=True)
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc


@events.test_start.add_listener
def start_run(environment: Environment, **kwargs) -> None:
    options = environment.parsed_options
    environment.load_run = LoadRun(options.request_limit, options.questions)


@events.test_stop.add_listener
def save_traces(environment: Environment, **kwargs) -> None:
    run = environment.load_run
    manifest = {
        "started_at": run.started_at.isoformat(),
        "finished_at": datetime.now(UTC).isoformat(),
        "trace_ids": run.trace_ids,
    }
    try:
        environment.parsed_options.trace_file.write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
    except OSError:
        environment.process_exit_code = 1
        raise


class AskUser(HttpUser):
    host = "http://127.0.0.1:8000"
    wait_time = between(0.1, 0.3)

    @task
    def ask(self) -> None:
        run = self.environment.load_run
        if run.started >= run.limit:
            return
        # Locust runs these greenlets cooperatively. Reserve a slot before any I/O.
        run.started += 1
        with self.client.post(
            "/ask",
            json={"question": next(run.questions)},
            timeout=60,
            allow_redirects=False,
            catch_response=True,
        ) as response:
            if response.status_code == 200:
                try:
                    trace_id = response.json().get("trace_id")
                except (ValueError, AttributeError):
                    response.failure("Resposta de /ask não é um objeto JSON.")
                else:
                    if isinstance(trace_id, str) and trace_id.strip():
                        run.trace_ids.append(trace_id.strip())
            elif 200 <= response.status_code < 400:
                response.failure(f"Status inesperado em /ask ({response.status_code}).")

        # The context manager records the last request's statistics before the runner quits.
        run.completed += 1
        if run.completed == run.limit:
            gevent.spawn(self.environment.runner.quit)
