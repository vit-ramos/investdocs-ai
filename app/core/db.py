"""Async SQLAlchemy engine, session factory and ORM models (documents and chunks)."""

from collections.abc import AsyncIterator
from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.config import Settings, get_settings
from app.core.schemas import DocType

EMBEDDING_DIM = 1536
"""Dimension of the `chunks.embedding` column (text-embedding-3-small)."""


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


class DocumentRow(Base):
    """Row of the `documents` table."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "doc_type IN (" + ", ".join(f"'{t.value}'" for t in DocType) + ")",
            name="ck_documents_doc_type",
        ),
        Index("ix_documents_fund_id", "fund_id"),
    )

    doc_id: Mapped[str] = mapped_column(Text, primary_key=True)
    fund_id: Mapped[str] = mapped_column(Text, nullable=False)
    fund_name: Mapped[str] = mapped_column(Text, nullable=False)
    doc_type: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    reference_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    sha256: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ChunkRow(Base):
    """Row of the `chunks` table (text, embedding and generated full-text vector)."""

    __tablename__ = "chunks"
    __table_args__ = (
        Index("ix_chunks_doc_id", "doc_id"),
        Index("ix_chunks_tsv", "tsv", postgresql_using="gin"),
        Index(
            "ix_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    chunk_id: Mapped[str] = mapped_column(Text, primary_key=True)
    doc_id: Mapped[str] = mapped_column(
        Text, ForeignKey("documents.doc_id", ondelete="CASCADE"), nullable=False
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM), nullable=False)
    tsv: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('portuguese', \"text\")", persisted=True),
        nullable=False,
    )


def create_engine(settings: Settings | None = None) -> AsyncEngine:
    """Build an `AsyncEngine` from `Settings.database_url` (asyncpg driver).

    `pgvector.sqlalchemy.Vector` sends values in text format, so no asyncpg codec
    registration (`register_vector`) is needed; registering the binary codec would in fact
    break that path because the bind processor already produces a string.
    """
    settings = settings or get_settings()
    return create_async_engine(settings.database_url, pool_pre_ping=True)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Session factory bound to `engine`; objects stay usable after commit."""
    return async_sessionmaker(engine, expire_on_commit=False)


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Lazily create the process-wide engine and session factory."""
    global _engine, _session_factory
    if _session_factory is None:
        _engine = create_engine()
        _session_factory = create_session_factory(_engine)
    return _session_factory


async def get_session() -> AsyncIterator[AsyncSession]:
    """Dependency yielding a session; the caller is responsible for committing."""
    async with get_session_factory()() as session:
        yield session


async def dispose_engine() -> None:
    """Dispose the process-wide engine (call on application shutdown)."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None
