"""Pure retrieval metrics: hit@k, source recall, reciprocal rank and aggregation.

A retrieved chunk covers a source when its filename and page match that source.
"""

from collections.abc import Mapping, Sequence

from app.core.schemas import GoldenItem, RetrievedChunk, SourceRef


def _covers_source(chunk: RetrievedChunk, source: SourceRef) -> bool:
    return chunk.filename == source.doc and chunk.page_number in source.pages


def is_relevant(chunk: RetrievedChunk, item: GoldenItem) -> bool:
    """Return True if the chunk covers any of the item's sources."""
    return any(_covers_source(chunk, source) for source in item.sources)


def first_relevant_rank(retrieved: Sequence[RetrievedChunk], item: GoldenItem) -> int | None:
    """Return the 1-based position of the first relevant chunk, or None if there is none."""
    for position, chunk in enumerate(retrieved, start=1):
        if is_relevant(chunk, item):
            return position
    return None


def hit_at_k(retrieved: Sequence[RetrievedChunk], item: GoldenItem, k: int) -> float:
    """Return 1.0 if any of the first `k` retrieved chunks is relevant, else 0.0."""
    return 1.0 if any(is_relevant(chunk, item) for chunk in retrieved[:k]) else 0.0


def source_recall_at_k(retrieved: Sequence[RetrievedChunk], item: GoldenItem, k: int) -> float:
    """Return the fraction of sources covered by at least one of the first k chunks."""
    if not item.sources:
        return 0.0
    top_chunks = retrieved[:k]
    covered = sum(
        any(_covers_source(chunk, source) for chunk in top_chunks) for source in item.sources
    )
    return covered / len(item.sources)


def reciprocal_rank(retrieved: Sequence[RetrievedChunk], item: GoldenItem) -> float:
    """Return 1 / position of the first relevant chunk, or 0.0 if none is relevant."""
    rank = first_relevant_rank(retrieved, item)
    return 0.0 if rank is None else 1.0 / rank


def item_metrics(
    retrieved: Sequence[RetrievedChunk], item: GoldenItem, ks: Sequence[int]
) -> dict[str, float]:
    """Compute hit and source recall for each k, plus reciprocal rank."""
    metrics = {f"hit@{k}": hit_at_k(retrieved, item, k) for k in ks}
    metrics.update({f"source_recall@{k}": source_recall_at_k(retrieved, item, k) for k in ks})
    metrics["mrr"] = reciprocal_rank(retrieved, item)
    return metrics


def aggregate(rows: Sequence[Mapping[str, float]], keys: Sequence[str]) -> dict[str, float]:
    """Average each metric in `keys` across `rows`; every key is 0.0 when there are no rows."""
    if not rows:
        return {key: 0.0 for key in keys}
    return {key: sum(row[key] for row in rows) / len(rows) for key in keys}
