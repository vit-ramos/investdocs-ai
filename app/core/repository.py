"""Persistence of documents and chunks. Pydantic schemas cross the boundary; ORM stays inside.

The repository never commits: the caller owns the transaction.
"""

from collections.abc import Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import EMBEDDING_DIM, ChunkRow, DocumentRow
from app.core.schemas import Chunk, DocType, DocumentMeta

_DOC_COLUMNS = (
    "fund_id",
    "fund_name",
    "doc_type",
    "source_url",
    "filename",
    "reference_date",
    "sha256",
)


def _to_meta(row: DocumentRow) -> DocumentMeta:
    return DocumentMeta(
        doc_id=row.doc_id,
        fund_id=row.fund_id,
        fund_name=row.fund_name,
        doc_type=DocType(row.doc_type),
        source_url=row.source_url,
        filename=row.filename,
        reference_date=row.reference_date,
        sha256=row.sha256,
    )


def _to_chunk(row: ChunkRow) -> Chunk:
    return Chunk(
        chunk_id=row.chunk_id,
        doc_id=row.doc_id,
        page_number=row.page_number,
        chunk_index=row.chunk_index,
        text=row.text,
        token_count=row.token_count,
    )


class Repository:
    """Async data access for `documents` and `chunks`."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def upsert_document(self, meta: DocumentMeta) -> None:
        """Insert the document or update it in place if `doc_id` already exists.

        A different `doc_id` carrying an already-stored `sha256` violates the unique
        constraint and raises `sqlalchemy.exc.IntegrityError`.
        """
        values = meta.model_dump() | {"doc_type": meta.doc_type.value}
        stmt = pg_insert(DocumentRow).values(**values)
        stmt = stmt.on_conflict_do_update(
            index_elements=[DocumentRow.doc_id],
            set_={col: stmt.excluded[col] for col in _DOC_COLUMNS} | {"updated_at": func.now()},
        )
        await self._session.execute(stmt)

    async def get_document_by_sha(self, sha256: str) -> DocumentMeta | None:
        row = (
            await self._session.execute(select(DocumentRow).where(DocumentRow.sha256 == sha256))
        ).scalar_one_or_none()
        return _to_meta(row) if row else None

    async def get_document(self, doc_id: str) -> DocumentMeta | None:
        row = await self._session.get(DocumentRow, doc_id)
        return _to_meta(row) if row else None

    async def delete_chunks(self, doc_id: str) -> int:
        """Delete all chunks of a document and return how many were removed."""
        result = await self._session.execute(delete(ChunkRow).where(ChunkRow.doc_id == doc_id))
        return result.rowcount or 0

    async def insert_chunks(
        self, chunks: Sequence[Chunk], embeddings: Sequence[Sequence[float]]
    ) -> None:
        """Insert chunks with their embeddings (same length, each `EMBEDDING_DIM` floats).

        Raises:
            ValueError: on length mismatch or wrong embedding dimension.
        """
        if len(chunks) != len(embeddings):
            raise ValueError(
                f"chunks and embeddings differ in size: {len(chunks)} != {len(embeddings)}"
            )
        for i, emb in enumerate(embeddings):
            if len(emb) != EMBEDDING_DIM:
                raise ValueError(
                    f"embedding {i} has dimension {len(emb)}, expected {EMBEDDING_DIM}"
                )
        if not chunks:
            return
        rows = [
            {
                "chunk_id": c.chunk_id,
                "doc_id": c.doc_id,
                "page_number": c.page_number,
                "chunk_index": c.chunk_index,
                "text": c.text,
                "token_count": c.token_count,
                "embedding": list(emb),
            }
            for c, emb in zip(chunks, embeddings, strict=True)
        ]
        await self._session.execute(pg_insert(ChunkRow), rows)

    async def list_documents(self, fund_id: str | None = None) -> list[DocumentMeta]:
        stmt = select(DocumentRow).order_by(DocumentRow.fund_id, DocumentRow.doc_id)
        if fund_id is not None:
            stmt = stmt.where(DocumentRow.fund_id == fund_id)
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_meta(r) for r in rows]

    async def list_funds(self) -> list[tuple[str, str]]:
        """Distinct `(fund_id, fund_name)` pairs, ordered by `fund_id`."""
        stmt = (
            select(DocumentRow.fund_id, func.min(DocumentRow.fund_name))
            .group_by(DocumentRow.fund_id)
            .order_by(DocumentRow.fund_id)
        )
        return [(fid, name) for fid, name in (await self._session.execute(stmt)).all()]

    async def get_chunks_by_ids(self, ids: Sequence[str]) -> list[Chunk]:
        """Fetch chunks, returned in the order of `ids`; unknown ids are skipped."""
        if not ids:
            return []
        rows = (
            (await self._session.execute(select(ChunkRow).where(ChunkRow.chunk_id.in_(ids))))
            .scalars()
            .all()
        )
        by_id = {r.chunk_id: r for r in rows}
        return [_to_chunk(by_id[i]) for i in ids if i in by_id]
