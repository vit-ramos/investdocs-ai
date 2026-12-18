"""Aggregate Ragas scores and write the run report."""

import re
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from statistics import fmean
from tempfile import NamedTemporaryFile

from pydantic import BaseModel

RESULTS_DIR = Path("eval/results")
METRICS = ("faithfulness", "answer_relevancy", "context_precision")


class RagasItemResult(BaseModel):
    id: str
    kind: str
    refused: bool
    scores: dict[str, float | None]


class MetricSummary(BaseModel):
    mean: float | None
    n_scored: int


class RagasReport(BaseModel):
    config: str
    dataset: str
    pipeline: str
    n_items: int
    n_refused: int
    metrics: dict[str, MetricSummary]
    items: list[RagasItemResult]


def config_name(value: str) -> str:
    """Validate the experiment name before using it in a path."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value):
        raise ValueError("Use um nome iniciado por letra ou número, com letras, números, . _ ou -.")
    return value


def summarize_ragas(
    items: Sequence[RagasItemResult], *, config: str, dataset: str, pipeline: str
) -> RagasReport:
    metrics = {}
    for name in METRICS:
        scores = [score for item in items if (score := item.scores.get(name)) is not None]
        metrics[name] = MetricSummary(mean=fmean(scores) if scores else None, n_scored=len(scores))
    return RagasReport(
        config=config,
        dataset=dataset,
        pipeline=pipeline,
        n_items=len(items),
        n_refused=sum(item.refused for item in items),
        metrics=metrics,
        items=list(items),
    )


def render_markdown(report: RagasReport) -> str:
    lines = [
        f"# Avaliação Ragas · {report.config}",
        "",
        f"Conjunto `{report.dataset}` · Pipeline `{report.pipeline}`",
        "",
        f"Foram avaliados {report.n_items} itens, com {report.n_refused} recusas.",
        "Cada média usa os itens com pontuação disponível para a métrica.",
        "",
        "| Métrica | Média | Itens pontuados |",
        "| --- | ---: | ---: |",
    ]
    for name, metric in report.metrics.items():
        mean = f"{metric.mean:.4f}" if metric.mean is not None else "—"
        lines.append(f"| {name} | {mean} | {metric.n_scored} |")
    return "\n".join(lines) + "\n"


def write_text(path: Path, content: str) -> None:
    """Replace a report atomically without sharing temporary files between runs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as temp:
        temp_path = Path(temp.name)
        try:
            temp.write(content)
            temp.close()
            temp_path.replace(path)
        finally:
            temp_path.unlink(missing_ok=True)


def write_report(report: RagasReport, out_dir: Path = RESULTS_DIR) -> tuple[Path, Path]:
    """Write the dated Markdown report and update latest.json."""
    date = datetime.now(UTC).date().isoformat()
    markdown = out_dir / f"{date}_{config_name(report.config)}.md"
    latest = out_dir / "latest.json"
    write_text(markdown, render_markdown(report))
    write_text(latest, report.model_dump_json(indent=2) + "\n")
    return markdown, latest
