"""Pure retrieval metrics: hit@k, reciprocal rank and their aggregation.

A retrieved chunk is relevant to a golden item when it comes from the expected document
(`filename == item.doc`) and from one of the expected pages (`item.pages`).
"""

from collections.abc import Mapping, Sequence

from app.core.schemas import GoldenItem, RetrievedChunk


def is_relevant(chunk: RetrievedChunk, item: GoldenItem) -> bool:
    """Return True if the chunk comes from the expected document and one expected page."""
    if item.doc is None:
        return False
    return chunk.filename == item.doc and chunk.page_number in item.pages


def first_relevant_rank(retrieved: Sequence[RetrievedChunk], item: GoldenItem) -> int | None:
    """Return the 1-based position of the first relevant chunk, or None if there is none."""
    for position, chunk in enumerate(retrieved, start=1):
        if is_relevant(chunk, item):
            return position
    return None


def hit_at_k(retrieved: Sequence[RetrievedChunk], item: GoldenItem, k: int) -> float:
    """Return 1.0 if any of the first `k` retrieved chunks is relevant, else 0.0."""
    return 1.0 if any(is_relevant(chunk, item) for chunk in retrieved[:k]) else 0.0


def reciprocal_rank(retrieved: Sequence[RetrievedChunk], item: GoldenItem) -> float:
    """Return 1 / position of the first relevant chunk, or 0.0 if none is relevant."""
    rank = first_relevant_rank(retrieved, item)
    return 0.0 if rank is None else 1.0 / rank


def item_metrics(
    retrieved: Sequence[RetrievedChunk], item: GoldenItem, ks: Sequence[int]
) -> dict[str, float]:
    """Compute the per-item metrics: `hit@k` for each k in `ks`, plus `mrr` (reciprocal rank)."""
    metrics = {f"hit@{k}": hit_at_k(retrieved, item, k) for k in ks}
    metrics["mrr"] = reciprocal_rank(retrieved, item)
    return metrics


def aggregate(rows: Sequence[Mapping[str, float]], keys: Sequence[str]) -> dict[str, float]:
    """Average each metric in `keys` across `rows`; every key is 0.0 when there are no rows."""
    if not rows:
        return {key: 0.0 for key in keys}
    return {key: sum(row[key] for row in rows) / len(rows) for key in keys}
