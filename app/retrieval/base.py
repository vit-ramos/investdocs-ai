"""Retrieval contracts shared by retrievers, rerankers, the agent and the eval runners."""

from typing import Protocol, runtime_checkable

from app.core.schemas import RetrievedChunk


@runtime_checkable
class Retriever(Protocol):
    """Returns the `k` most relevant chunks for a query, best first."""

    async def search(
        self, query: str, k: int, fund_ids: list[str] | None = None
    ) -> list[RetrievedChunk]: ...


@runtime_checkable
class Reranker(Protocol):
    """Reorders candidate chunks by relevance to the query and keeps the best `top_n`."""

    async def rerank(
        self, query: str, chunks: list[RetrievedChunk], top_n: int
    ) -> list[RetrievedChunk]: ...
