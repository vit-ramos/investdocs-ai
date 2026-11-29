"""Full-text retriever over the `tsvector` column of `chunks` (Portuguese stemming, ts_rank_cd)."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import ChunkRow, DocumentRow
from app.core.schemas import RetrievedChunk

_FTS_CONFIG = "portuguese"


class BM25Retriever:
    """Ranks chunks by full-text match of the query against `chunks.tsv`.

    The query is parsed with `websearch_to_tsquery('portuguese', ...)`, so it accepts free
    text (implicit AND, quoted phrases, `or`, `-term`) and never raises on punctuation. Scores
    come from `ts_rank_cd`, which is cover-density based and favours chunks where the matching
    terms appear close together and repeatedly. The name follows the usual "BM25" label for
    lexical retrieval; it is not the BM25 formula.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def search(
        self, query: str, k: int, fund_ids: list[str] | None = None
    ) -> list[RetrievedChunk]:
        """Return up to `k` chunks matching `query`, best first.

        Ties on score are broken by `chunk_id` so results are deterministic. When `fund_ids`
        is non-empty, only chunks of documents belonging to those funds are considered; `None`
        or an empty list means no filter (same as `VectorRetriever`).

        Raises:
            ValueError: if `k < 1` or `query` is empty or only whitespace.
        """
        if k < 1:
            raise ValueError(f"k must be >= 1, got {k}")
        query = query.strip()
        if not query:
            raise ValueError("query must not be empty")

        tsq = func.websearch_to_tsquery(_FTS_CONFIG, query)
        score = func.ts_rank_cd(ChunkRow.tsv, tsq)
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
                score.label("score"),
            )
            .join(DocumentRow, DocumentRow.doc_id == ChunkRow.doc_id)
            .where(ChunkRow.tsv.op("@@")(tsq))
            .order_by(score.desc(), ChunkRow.chunk_id)
            .limit(k)
        )
        if fund_ids:
            stmt = stmt.where(DocumentRow.fund_id.in_(fund_ids))

        async with self._session_factory() as session:
            rows = (await session.execute(stmt)).all()

        return [
            RetrievedChunk(
                chunk_id=row.chunk_id,
                doc_id=row.doc_id,
                page_number=row.page_number,
                chunk_index=row.chunk_index,
                text=row.text,
                token_count=row.token_count,
                score=float(row.score),
                retriever="bm25",
                filename=row.filename,
                fund_id=row.fund_id,
            )
            for row in rows
        ]
