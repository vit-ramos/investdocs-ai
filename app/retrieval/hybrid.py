"""Hybrid retrieval: run several retrievers in parallel and fuse them with RRF."""

import asyncio
from collections.abc import Sequence

from app.core.schemas import RetrievedChunk
from app.retrieval.base import Reranker, Retriever


def rrf_fuse(
    result_lists: list[list[RetrievedChunk]],
    k_rrf: int = 60,
    weights: list[float] | None = None,
) -> list[RetrievedChunk]:
    """Fuse ranked result lists with weighted Reciprocal Rank Fusion.

    A chunk at 1-based rank `r` in list `i` adds `weights[i] / (k_rrf + r)` to its score.
    Chunks are deduplicated by `chunk_id`; the stored chunk is the one from the first list in
    which it appears. Within a single list only the first occurrence of a chunk counts.

    The output is sorted by fused score (descending), then by the best individual rank, then by
    `chunk_id`. Each returned chunk has `score` set to its fused score and `retriever="hybrid"`.
    """
    if weights is None:
        weights = [1.0] * len(result_lists)
    if len(weights) != len(result_lists):
        raise ValueError("weights must have the same length as result_lists")

    scores: dict[str, float] = {}
    best_ranks: dict[str, int] = {}
    chunks: dict[str, RetrievedChunk] = {}
    for weight, results in zip(weights, result_lists, strict=True):
        seen_in_list: set[str] = set()
        for rank, chunk in enumerate(results, start=1):
            chunk_id = chunk.chunk_id
            if chunk_id in seen_in_list:
                continue
            seen_in_list.add(chunk_id)
            scores[chunk_id] = scores.get(chunk_id, 0.0) + weight / (k_rrf + rank)
            best_ranks[chunk_id] = min(best_ranks.get(chunk_id, rank), rank)
            chunks.setdefault(chunk_id, chunk)

    ordered = sorted(scores, key=lambda cid: (-scores[cid], best_ranks[cid], cid))
    return [
        chunks[cid].model_copy(update={"score": scores[cid], "retriever": "hybrid"})
        for cid in ordered
    ]


class HybridRetriever:
    """Retriever that fuses several retrievers with RRF and optionally reranks the fused list.

    Each underlying retriever fetches `candidate_k or max(k * 3, 20)` candidates. Errors raised
    by any underlying retriever propagate to the caller.
    """

    def __init__(
        self,
        retrievers: Sequence[Retriever],
        k_rrf: int = 60,
        candidate_k: int | None = None,
        weights: list[float] | None = None,
        reranker: Reranker | None = None,
    ) -> None:
        if not retrievers:
            raise ValueError("HybridRetriever needs at least one retriever")
        if weights is not None and len(weights) != len(retrievers):
            raise ValueError("weights must have the same length as retrievers")
        if candidate_k is not None and candidate_k < 1:
            raise ValueError("candidate_k must be >= 1")
        self._retrievers: list[Retriever] = list(retrievers)
        self._k_rrf = k_rrf
        self._candidate_k = candidate_k
        self._weights = list(weights) if weights is not None else None
        self._reranker = reranker

    async def search(
        self, query: str, k: int, fund_ids: list[str] | None = None
    ) -> list[RetrievedChunk]:
        if k < 1:
            raise ValueError("k must be >= 1")
        per_retriever_k = self._candidate_k or max(k * 3, 20)
        result_lists = await asyncio.gather(
            *(
                retriever.search(query, per_retriever_k, fund_ids=fund_ids)
                for retriever in self._retrievers
            )
        )
        fused = rrf_fuse(list(result_lists), k_rrf=self._k_rrf, weights=self._weights)
        if self._reranker is not None:
            return await self._reranker.rerank(query, fused, top_n=k)
        return fused[:k]
