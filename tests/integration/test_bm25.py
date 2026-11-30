from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.db import create_session_factory
from app.core.fakes import FakeEmbeddingClient
from app.core.repository import Repository
from app.core.schemas import Chunk, DocType, DocumentMeta
from app.retrieval.bm25 import BM25Retriever

pytestmark = pytest.mark.integration


def make_doc(doc_id: str, fund_id: str, sha: str, filename: str) -> DocumentMeta:
    return DocumentMeta(
        doc_id=doc_id,
        fund_id=fund_id,
        fund_name=f"Fundo {fund_id}",
        doc_type=DocType.lamina,
        source_url="https://example.com/doc.pdf",
        filename=filename,
        reference_date=date(2025, 1, 31),
        sha256=sha,
    )


def make_chunk(doc_id: str, index: int, text_: str) -> Chunk:
    return Chunk(
        chunk_id=f"{doc_id}:{index}",
        doc_id=doc_id,
        page_number=1,
        chunk_index=index,
        text=text_,
        token_count=10,
    )


@pytest.fixture
async def session_factory(db_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Clean database seeded with two funds; data is committed so BM25Retriever can see it."""
    async with db_engine.begin() as conn:
        await conn.execute(text("TRUNCATE TABLE chunks, documents CASCADE"))

    factory = create_session_factory(db_engine)
    fake_embeddings = FakeEmbeddingClient()

    docs = [
        make_doc("doc1", "fundA", "a" * 64, "fundo_a.pdf"),
        make_doc("doc2", "fundB", "b" * 64, "fundo_b.pdf"),
    ]
    chunks = [
        make_chunk("doc1", 0, "A taxa de performance é cobrada somente sobre o ganho excedente."),
        make_chunk("doc1", 1, "Rentabilidade histórica do fundo no período."),
        # Repeated term with a higher chunk_index: it must rank first by score, not by id.
        make_chunk("doc1", 5, "Fundo fundo fundo fundo, o fundo investe no fundo."),
        make_chunk("doc2", 0, "Taxas de administração incidem sobre o patrimônio líquido."),
    ]
    embeddings = await fake_embeddings.embed([c.text for c in chunks])

    async with factory() as session:
        repo = Repository(session)
        for doc in docs:
            await repo.upsert_document(doc)
        await repo.insert_chunks(chunks, embeddings)
        await session.commit()

    return factory


async def test_exact_phrase_finds_chunk(session_factory):
    results = await BM25Retriever(session_factory).search("taxa de performance", k=10)
    assert [r.chunk_id for r in results] == ["doc1:0"]


async def test_portuguese_stemming_plural_matches_singular(session_factory):
    # "taxas" must match chunks containing "taxa" (and the plural form in doc2).
    ids = {r.chunk_id for r in await BM25Retriever(session_factory).search("taxas", k=10)}
    assert ids == {"doc1:0", "doc2:0"}


async def test_nonexistent_term_returns_empty(session_factory):
    assert await BM25Retriever(session_factory).search("criptomoeda", k=10) == []


async def test_fund_filter_restricts_results(session_factory):
    retriever = BM25Retriever(session_factory)
    only_b = await retriever.search("taxa", k=10, fund_ids=["fundB"])
    assert [r.chunk_id for r in only_b] == ["doc2:0"]
    assert only_b[0].fund_id == "fundB"

    assert await retriever.search("taxa", k=10, fund_ids=["fundZ"]) == []
    both = {r.chunk_id for r in await retriever.search("taxa", k=10, fund_ids=None)}
    assert both == {"doc1:0", "doc2:0"}
    # An empty list means "no filter", same as VectorRetriever.
    empty = {r.chunk_id for r in await retriever.search("taxa", k=10, fund_ids=[])}
    assert empty == both


async def test_k_limits_number_of_results(session_factory):
    # Two chunks match "fundo" (doc1:1 and doc1:5); k=1 must truncate to the best one.
    results = await BM25Retriever(session_factory).search("fundo", k=1)
    assert [r.chunk_id for r in results] == ["doc1:5"]


async def test_results_ordered_by_relevance(session_factory):
    results = await BM25Retriever(session_factory).search("fundo", k=10)
    # doc1:5 repeats "fundo" five times and must come before single-occurrence chunks.
    assert results[0].chunk_id == "doc1:5"
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)


async def test_result_metadata_and_retriever_label(session_factory):
    (result,) = await BM25Retriever(session_factory).search("performance", k=5)
    assert result.retriever == "bm25"
    assert result.filename == "fundo_a.pdf"
    assert result.fund_id == "fundA"
    assert result.page_number == 1
    assert isinstance(result.score, float)
    assert result.score > 0
