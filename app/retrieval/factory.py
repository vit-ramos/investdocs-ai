"""Build the configured retrieval pipeline."""

from dataclasses import dataclass
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.db import create_engine, create_session_factory
from app.core.interfaces import EmbeddingClient
from app.core.providers import build_embedding_client
from app.core.schemas import RetrievedChunk
from app.core.tracing import TracedReranker, TracedRetriever
from app.retrieval.base import Reranker, Retriever
from app.retrieval.bm25 import BM25Retriever
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.rerank import build_reranker
from app.retrieval.vector import VectorRetriever

RetrievalMode = Literal["vector", "bm25", "hybrid"]


@dataclass
class _RerankedRetriever:
    retriever: Retriever
    reranker: Reranker

    async def search(
        self, query: str, k: int, fund_ids: list[str] | None = None
    ) -> list[RetrievedChunk]:
        if k < 1:
            raise ValueError("k must be >= 1")
        candidates = await self.retriever.search(query, max(k * 3, 20), fund_ids)
        return await self.reranker.rerank(query, candidates, top_n=k)


def build_retriever(
    settings: Settings,
    *,
    mode: RetrievalMode = "hybrid",
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    embedder: EmbeddingClient | None = None,
    traced: bool = False,
) -> Retriever:
    """Compose retrieval and optional reranking with the supplied application dependencies."""
    if mode not in ("vector", "bm25", "hybrid"):
        raise ValueError(f"unknown retrieval mode: {mode}")
    if session_factory is None:
        session_factory = create_session_factory(create_engine(settings))

    retrievers: list[Retriever] = []
    if mode in ("vector", "hybrid"):
        if embedder is None:
            embedder = build_embedding_client(settings)
        retrievers.append(VectorRetriever(session_factory, embedder))
    if mode in ("bm25", "hybrid"):
        retrievers.append(BM25Retriever(session_factory))

    reranker = None if settings.reranker == "none" else build_reranker(settings)
    if traced:
        retrievers = [TracedRetriever(r, f"retrieval.{type(r).__name__}") for r in retrievers]
        if reranker is not None:
            reranker = TracedReranker(reranker)

    if mode == "hybrid":
        retriever: Retriever = HybridRetriever(retrievers, reranker=reranker)
    else:
        (retriever,) = retrievers
        if reranker is not None:
            retriever = _RerankedRetriever(retriever, reranker)
    return TracedRetriever(retriever, "retrieval") if traced else retriever
