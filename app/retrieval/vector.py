"""Dense retrieval over pgvector using cosine distance."""

import time

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import ChunkRow, DocumentRow
from app.core.interfaces import EmbeddingClient
from app.core.logging import get_logger
from app.core.schemas import RetrievedChunk

logger = get_logger(__name__)


def build_vector_query(query_vec: list[float], k: int, fund_ids: list[str] | None = None) -> Select:
    """Build the cosine-distance top-`k` statement, optionally filtered by fund."""
    distance = ChunkRow.embedding.cosine_distance(query_vec).label("distance")
    stmt = (
        select(
            ChunkRow.chunk_id,
            ChunkRow.doc_id,
            ChunkRow.page_number,
            ChunkRow.chunk_index,
            ChunkRow.text,
            ChunkRow.token_count,
            DocumentRow.filename,
            DocumentRow.fund_id,
            distance,
        )
        .join(DocumentRow, DocumentRow.doc_id == ChunkRow.doc_id)
        .order_by(distance, ChunkRow.chunk_id)
        .limit(k)
    )
    if fund_ids:
        stmt = stmt.where(DocumentRow.fund_id.in_(fund_ids))
    return stmt


class VectorRetriever:
    """Embeds the query and returns the nearest chunks by cosine distance."""

    def __init__(
        self, session_factory: async_sessionmaker[AsyncSession], embedder: EmbeddingClient
    ) -> None:
        self._session_factory = session_factory
        self._embedder = embedder

    async def search(
        self, query: str, k: int, fund_ids: list[str] | None = None
    ) -> list[RetrievedChunk]:
        """Return up to `k` chunks, best first; `score = 1 - cosine distance`.

        Raises:
            ValueError: if `k < 1` or the query is empty/whitespace.
        """
        if k < 1:
            raise ValueError(f"k must be >= 1, got {k}")
        if not query.strip():
            raise ValueError("query must not be empty")

        start = time.perf_counter()
        (query_vec,) = await self._embedder.embed([query])
        stmt = build_vector_query(query_vec, k, fund_ids)
        async with self._session_factory() as session:
            rows = (await session.execute(stmt)).all()

        results = [
            RetrievedChunk(
                chunk_id=chunk_id,
                doc_id=doc_id,
                page_number=page_number,
                chunk_index=chunk_index,
                text=text,
                token_count=token_count,
                score=1.0 - float(dist),
                retriever="vector",
                filename=filename,
                fund_id=fund_id,
            )
            for (
                chunk_id,
                doc_id,
                page_number,
                chunk_index,
                text,
                token_count,
                filename,
                fund_id,
                dist,
            ) in rows
        ]
        logger.debug(
            "vector_search",
            k=k,
            results=len(results),
            fund_filter=bool(fund_ids),
            latency_ms=round((time.perf_counter() - start) * 1000, 2),
        )
        return results
