"""Run a Retriever over the golden set and report hit@k, source recall and MRR.

Adversarial items are skipped: they have no expected source, so they measure refusals, not
retrieval. Use `app/core/schemas.py::GoldenItem` as the item format.
"""

from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, ValidationError

from app.core.schemas import GoldenItem
from app.retrieval.base import Retriever
from eval.metrics import aggregate, first_relevant_rank, item_metrics

DEFAULT_KS: tuple[int, ...] = (1, 3, 5, 10)


class ItemResult(BaseModel):
    """Outcome of one golden item: the 1-based rank of its first relevant chunk, if any."""

    id: str
    kind: str
    first_relevant_rank: int | None


class KindSummary(BaseModel):
    """Aggregated metrics for a group of items (all items, or one `kind`)."""

    n_items: int
    hit_at: dict[int, float]
    source_recall_at: dict[int, float]
    mrr: float


class RetrievalReport(BaseModel):
    """Full result of one retrieval evaluation run."""

    config: str
    use_fund_filter: bool
    ks: list[int]
    n_items: int
    hit_at: dict[int, float]
    source_recall_at: dict[int, float]
    mrr: float
    by_kind: dict[str, KindSummary]
    items: list[ItemResult]


def _summarize(rows: Sequence[dict[str, float]], ks: Sequence[int]) -> KindSummary:
    """Average the per-item metric rows into a KindSummary."""
    keys = [f"{metric}@{k}" for metric in ("hit", "source_recall") for k in ks] + ["mrr"]
    averaged = aggregate(rows, keys)
    return KindSummary(
        n_items=len(rows),
        hit_at={k: averaged[f"hit@{k}"] for k in ks},
        source_recall_at={k: averaged[f"source_recall@{k}"] for k in ks},
        mrr=averaged["mrr"],
    )


async def run_retrieval_eval(
    retriever: Retriever,
    items: Sequence[GoldenItem],
    ks: Sequence[int] = DEFAULT_KS,
    use_fund_filter: bool = False,
    config: str = "retrieval",
) -> RetrievalReport:
    """Run retrieval for non-adversarial items and summarize the retrieval metrics.

    The retriever is asked for `max(ks)` chunks. With `use_fund_filter=True` searches
    for single-source items with a fund ID are restricted to that fund.
    """
    if not ks or min(ks) < 1:
        raise ValueError("ks must be a non-empty sequence of positive integers")
    k_max = max(ks)
    evaluated = [item for item in items if item.kind != "adversarial"]

    results: list[ItemResult] = []
    rows_by_kind: dict[str, list[dict[str, float]]] = {}
    all_rows: list[dict[str, float]] = []
    for item in evaluated:
        fund_ids = (
            [item.fund_id] if use_fund_filter and item.fund_id and len(item.sources) == 1 else None
        )
        retrieved = await retriever.search(item.question, k_max, fund_ids=fund_ids)
        metrics = item_metrics(retrieved, item, ks)
        all_rows.append(metrics)
        rows_by_kind.setdefault(item.kind, []).append(metrics)
        results.append(
            ItemResult(
                id=item.id,
                kind=item.kind,
                first_relevant_rank=first_relevant_rank(retrieved, item),
            )
        )

    overall = _summarize(all_rows, ks)
    return RetrievalReport(
        config=config,
        use_fund_filter=use_fund_filter,
        ks=list(ks),
        n_items=overall.n_items,
        hit_at=overall.hit_at,
        source_recall_at=overall.source_recall_at,
        mrr=overall.mrr,
        by_kind={kind: _summarize(rows, ks) for kind, rows in sorted(rows_by_kind.items())},
        items=results,
    )


def load_golden(path: str | Path) -> list[GoldenItem]:
    """Load golden items from a JSONL file, skipping blank lines.

    Raises ValueError with the offending line number if a line is not a valid GoldenItem.
    """
    items: list[GoldenItem] = []
    with Path(path).open(encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                items.append(GoldenItem.model_validate_json(line))
            except ValidationError as exc:
                raise ValueError(f"{path}:{lineno}: invalid golden item: {exc}") from exc
    return items


def render_markdown(report: RetrievalReport) -> str:
    """Render a report as markdown: an overall table and a per-kind table."""
    metrics = [f"{metric}@{k}" for metric in ("hit", "source_recall") for k in report.ks]
    header = ["Grupo", "Itens", *metrics, "MRR"]
    separator = ["---"] * len(header)

    def row(label: str, summary: KindSummary) -> str:
        values = [f"{summary.hit_at[k]:.3f}" for k in report.ks]
        values.extend(f"{summary.source_recall_at[k]:.3f}" for k in report.ks)
        values.append(f"{summary.mrr:.3f}")
        return "| " + " | ".join([label, str(summary.n_items), *values]) + " |"

    overall = KindSummary(
        n_items=report.n_items,
        hit_at=report.hit_at,
        source_recall_at=report.source_recall_at,
        mrr=report.mrr,
    )
    lines = [
        f"# Avaliação de retrieval: {report.config}",
        "",
        f"- Filtro por fundo: {'sim' if report.use_fund_filter else 'não'}",
        "- Itens adversarial ignorados.",
        "",
        "## Geral",
        "",
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(separator) + " |",
        row("Geral", overall),
        "",
        "## Por tipo (kind)",
        "",
        "| " + " | ".join(["kind", *header[1:]]) + " |",
        "| " + " | ".join(separator) + " |",
    ]
    lines.extend(row(kind, summary) for kind, summary in report.by_kind.items())
    return "\n".join(lines) + "\n"


def write_report(
    report: RetrievalReport,
    out_dir: str | Path = "eval/results",
    name: str | None = None,
) -> tuple[Path, Path]:
    """Write `<name>.json` and `<name>.md` into `out_dir`; `name` defaults to the config name.

    Returns the paths of the JSON and markdown files.
    """
    stem = name or report.config
    if not stem or Path(stem).name != stem:
        raise ValueError(f"invalid report name: {stem!r}")
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    json_path = directory / f"{stem}.json"
    md_path = directory / f"{stem}.md"
    json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    return json_path, md_path
