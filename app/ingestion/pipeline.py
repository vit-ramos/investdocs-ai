"""Ingestion pipeline: PDF -> pages -> chunks -> embeddings -> database (one transaction).

Idempotent per document: a file whose sha256 is already stored for the same ``doc_id`` is
skipped; a new sha256 for an existing ``doc_id`` replaces that document's chunks.
"""

import asyncio
import hashlib
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.interfaces import EmbeddingClient
from app.core.logging import get_logger
from app.core.repository import Repository
from app.core.schemas import DocumentMeta
from app.ingestion.chunker import Tokenizer, chunk_pages
from app.ingestion.parser import parse_pdf

logger = get_logger(__name__)

# USD per 1M input tokens (OpenAI price list); unknown models are reported without a cost.
EMBEDDING_PRICE_PER_1M_TOKENS: dict[str, float] = {
    "text-embedding-3-small": 0.02,
    "text-embedding-3-large": 0.13,
    "text-embedding-ada-002": 0.10,
}


class IngestionError(Exception):
    """A document could not be ingested (hash mismatch, conflict, no text...)."""


class IngestStatus(StrEnum):
    created = "created"
    replaced = "replaced"
    skipped = "skipped"


@dataclass(frozen=True)
class IngestResult:
    """Outcome of ingesting one file. Counts are zero when the document was skipped."""

    doc_id: str
    status: IngestStatus
    pages: int = 0
    chunks: int = 0
    tokens: int = 0


def sha256_file(path: str | Path) -> str:
    """Hex sha256 of a file, read in blocks."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 16), b""):
            digest.update(block)
    return digest.hexdigest()


def _sha_if_exists(path: Path) -> str | None:
    return sha256_file(path) if path.is_file() else None


def estimate_embedding_cost(tokens: int, model: str) -> float | None:
    """Estimated USD cost of embedding ``tokens`` with ``model``; ``None`` if price unknown."""
    price = EMBEDDING_PRICE_PER_1M_TOKENS.get(model)
    return None if price is None else tokens * price / 1_000_000


async def ingest_file(
    path: str | Path,
    meta: DocumentMeta,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    embedder: EmbeddingClient,
    max_tokens: int = 500,
    overlap: int = 80,
    tokenizer: Tokenizer | None = None,
) -> IngestResult:
    """Parse, chunk, embed and store one PDF.

    The embeddings are computed before the transaction opens, so a failing API call leaves
    the database untouched. Document row, chunk deletion and chunk insertion are committed
    together.

    Raises:
        IngestionError: if the file hash differs from ``meta.sha256``, if the same content is
            already stored under another ``doc_id``, or if the PDF yields no text.
        PDFParseError: if the file is missing or not a readable PDF.
    """
    pdf_path = Path(path)
    actual_sha = await asyncio.to_thread(_sha_if_exists, pdf_path)
    if actual_sha is not None and actual_sha != meta.sha256:
        raise IngestionError(
            f"{meta.doc_id}: file sha256 {actual_sha[:12]}… differs from metadata "
            f"{meta.sha256[:12]}…"
        )

    async with session_factory() as session:
        repo = Repository(session)
        existing = await repo.get_document(meta.doc_id)
        if existing is not None and existing.sha256 == meta.sha256:
            logger.info("ingest_skipped", doc_id=meta.doc_id, reason="same sha256")
            return IngestResult(meta.doc_id, IngestStatus.skipped)
        same_content = await repo.get_document_by_sha(meta.sha256)
        if same_content is not None and same_content.doc_id != meta.doc_id:
            raise IngestionError(
                f"{meta.doc_id}: same file already ingested as {same_content.doc_id!r}"
            )

    pages = await asyncio.to_thread(parse_pdf, pdf_path)
    chunks = chunk_pages(meta.doc_id, pages, max_tokens, overlap, tokenizer)
    if not chunks:
        raise IngestionError(f"{meta.doc_id}: no text extracted (scanned PDF?)")
    embeddings = await embedder.embed([c.text for c in chunks])

    async with session_factory() as session, session.begin():
        repo = Repository(session)
        await repo.upsert_document(meta)
        await repo.delete_chunks(meta.doc_id)
        await repo.insert_chunks(chunks, embeddings)

    result = IngestResult(
        doc_id=meta.doc_id,
        status=IngestStatus.created if existing is None else IngestStatus.replaced,
        pages=len(pages),
        chunks=len(chunks),
        tokens=sum(c.token_count for c in chunks),
    )
    logger.info(
        "ingest_done",
        doc_id=result.doc_id,
        status=result.status.value,
        pages=result.pages,
        chunks=result.chunks,
        tokens=result.tokens,
    )
    return result
