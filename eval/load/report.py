"""Summarize a Locust run using public Langfuse observations and local timings."""

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from math import ceil
from pathlib import Path
from statistics import mean
from typing import Any

import httpx

from app.core.config import get_settings


def percentile(histogram: Counter[float], fraction: float) -> float | None:
    """Return the nearest-rank percentile of a weighted distribution."""
    total = histogram.total()
    if total == 0:
        return None
    rank = ceil(total * fraction)
    count = 0
    for value, frequency in sorted(histogram.items()):
        count += frequency
        if count >= rank:
            return value
    raise ValueError("Percentil fora do intervalo.")


def fetch_observations(
    client: httpx.Client,
    trace_ids: set[str],
    started_at: datetime,
    finished_at: datetime,
) -> dict[str, list[dict[str, Any]]]:
    """Read observations in the run window, retaining only the captured traces."""
    clock_margin = timedelta(minutes=1)
    params = {
        "fromStartTime": (started_at - clock_margin).isoformat(),
        "toStartTime": (finished_at + clock_margin).isoformat(),
        "fields": "core,basic,usage",
        "limit": "1000",
    }
    observations = defaultdict(list)
    while True:
        page = client.get("/api/public/v2/observations", params=params).raise_for_status().json()
        for observation in page["data"]:
            if observation["traceId"] in trace_ids:
                observations[observation["traceId"]].append(observation)
        cursor = page["meta"].get("cursor")
        if not cursor:
            return dict(observations)
        params["cursor"] = cursor


def trace_metrics(
    traces: dict[str, list[dict[str, Any]]],
) -> tuple[Counter[float], list[float]]:
    """Measure completed ask roots and sum costs across each trace's observations."""
    latencies: Counter[float] = Counter()
    costs = []
    for observations in traces.values():
        root = next(
            (
                row
                for row in observations
                if row.get("isRootObservation") and row.get("name") == "ask"
            ),
            None,
        )
        if root is None or not root.get("endTime"):
            continue
        start = datetime.fromisoformat(root["startTime"])
        end = datetime.fromisoformat(root["endTime"])
        latencies[(end - start).total_seconds()] += 1
        if any(
            row["type"] in {"GENERATION", "EMBEDDING"} and row.get("totalCost") is None
            for row in observations
        ):
            continue
        costs.append(sum(float(row.get("totalCost") or 0) for row in observations))
    return latencies, costs


def locust_metrics(stats_file: Path) -> tuple[int, int, Counter[float]]:
    """Read the POST /ask histogram from Locust's final JSON stats."""
    stats = json.loads(stats_file.read_text(encoding="utf-8"))
    for row in stats:
        if row["method"] == "POST" and row["name"] == "/ask":
            timings = Counter({int(ms) / 1000: n for ms, n in row["response_times"].items()})
            return row["num_requests"], row["num_failures"], timings
    return 0, 0, Counter()


def format_value(value: float | None, decimals: int) -> str:
    return "indisponível" if value is None else f"{value:.{decimals}f}"


def render_report(
    started_at: datetime,
    requests: int,
    failures: int,
    captured_traces: int,
    local_latencies: Counter[float],
    trace_latencies: Counter[float],
    costs: list[float],
    langfuse_status: str,
) -> str:
    cost = mean(costs) if costs else None
    lines = [
        f"# Teste de carga de {started_at.date()}",
        "",
        f"- Requisições POST /ask registradas pelo Locust: {requests}",
        f"- Falhas HTTP ou de resposta: {failures}",
        f"- Traces distintos capturados: {captured_traces}",
        "",
        "| Fonte | Amostras de latência | p50 (s) | p95 (s) | US$/consulta | Amostras de custo |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for source, timings, average, cost_count in (
        ("Langfuse (span ask)", trace_latencies, cost, len(costs)),
        ("Locust (tempo HTTP)", local_latencies, None, 0),
    ):
        p50 = format_value(percentile(timings, 0.5), 3)
        p95 = format_value(percentile(timings, 0.95), 3)
        lines.append(
            f"| {source} | {timings.total()} | {p50} | {p95} | "
            f"{format_value(average, 6)} | {cost_count} |"
        )
    if langfuse_status:
        lines.extend(("", langfuse_status))
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera o relatório Markdown do teste de carga.")
    parser.add_argument("--trace-file", type=Path, required=True, help="JSON dos traces da carga.")
    parser.add_argument("--stats-file", type=Path, required=True, help="JSON final do Locust.")
    parser.add_argument("--output", type=Path, help="Caminho de saída do relatório Markdown.")
    args = parser.parse_args()

    try:
        manifest = json.loads(args.trace_file.read_text(encoding="utf-8"))
        started_at = datetime.fromisoformat(manifest["started_at"])
        finished_at = datetime.fromisoformat(manifest["finished_at"])
        trace_ids = set(manifest["trace_ids"])
        requests, failures, local_latencies = locust_metrics(args.stats_file)
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.error(f"Falha ao ler os arquivos da carga: {exc}")

    settings = get_settings()
    trace_latencies: Counter[float] = Counter()
    costs: list[float] = []
    secret_key = settings.langfuse_secret_key.get_secret_value()
    if not (settings.langfuse_enabled and settings.langfuse_public_key and secret_key):
        status = "Langfuse desativado ou sem credenciais. A latência vem do Locust."
    elif not trace_ids:
        status = "A API não retornou trace IDs. A latência vem do Locust."
    else:
        try:
            with httpx.Client(
                base_url=settings.langfuse_host,
                auth=(settings.langfuse_public_key, secret_key),
                timeout=30,
            ) as client:
                traces = fetch_observations(client, trace_ids, started_at, finished_at)
            trace_latencies, costs = trace_metrics(traces)
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
            status = (
                f"Falha ao consultar o Langfuse ({type(exc).__name__}). A latência vem do Locust."
            )
        else:
            status = ""
            if trace_latencies.total() < len(trace_ids):
                status = (
                    "Há traces sem latência no Langfuse. Execute o relatório novamente "
                    "após a ingestão dos traces."
                )

    report = args.output or Path(f"eval/results/load_{started_at.date():%Y-%m-%d}.md")
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(
        render_report(
            started_at,
            requests,
            failures,
            len(trace_ids),
            local_latencies,
            trace_latencies,
            costs,
            status,
        ),
        encoding="utf-8",
    )
    print(f"Relatório gerado em {report}")


if __name__ == "__main__":
    main()
