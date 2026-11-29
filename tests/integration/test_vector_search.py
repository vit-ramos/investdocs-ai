import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.db import create_session_factory
from app.core.fakes import FakeEmbeddingClient
from app.core.repository import Repository
from app.retrieval.vector import VectorRetriever
from tests.integration.test_repository import make_chunk, make_doc

pytestmark = pytest.mark.integration

BODIES = {
    "docA": ["Taxa de administração de dois por cento", "Rentabilidade mensal do fundo A"],
    "docB": ["Política de investimento do fundo B", "Gestor e administrador do fundo B"],
}


@pytest.fixture
async def retriever(db_engine: AsyncEngine) -> VectorRetriever:
    async with db_engine.begin() as conn:
        await conn.execute(text("TRUNCATE TABLE chunks, documents CASCADE"))
    fake = FakeEmbeddingClient()
    factory = create_session_factory(db_engine)
    async with factory() as session:
        repo = Repository(session)
        for doc_id, fund, sha in [("docA", "fundA", "a" * 64), ("docB", "fundB", "b" * 64)]:
            await repo.upsert_document(
                make_doc(doc_id, fund, sha, filename=f"{doc_id}.pdf", fund_name=fund)
            )
            chunks = [make_chunk(i, doc_id, body) for i, body in enumerate(BODIES[doc_id])]
            embs = await fake.embed([c.text for c in chunks])
            await repo.insert_chunks(chunks, embs)
        await session.commit()
    return VectorRetriever(factory, fake)


async def test_exact_text_is_first_with_score_one(retriever: VectorRetriever):
    results = await retriever.search(BODIES["docB"][0], k=4)
    assert results[0].chunk_id == "docB:0"
    assert results[0].score == pytest.approx(1.0, abs=1e-4)
    assert results[0].retriever == "vector"
    assert [r.score for r in results] == sorted((r.score for r in results), reverse=True)


async def test_fund_filter_excludes_other_funds(retriever: VectorRetriever):
    results = await retriever.search(BODIES["docB"][0], k=10, fund_ids=["fundA"])
    assert {r.fund_id for r in results} == {"fundA"}
    assert len(results) == 2
    both = await retriever.search(BODIES["docB"][0], k=10, fund_ids=["fundA", "fundB"])
    assert len(both) == 4
    assert len(await retriever.search(BODIES["docB"][0], k=10, fund_ids=[])) == 4


async def test_k_limits_results(retriever: VectorRetriever):
    assert len(await retriever.search(BODIES["docA"][0], k=1)) == 1
    assert len(await retriever.search(BODIES["docA"][0], k=3)) == 3


async def test_metadata_fields(retriever: VectorRetriever):
    results = await retriever.search(BODIES["docA"][1], k=1)
    r = results[0]
    assert (r.chunk_id, r.doc_id, r.filename, r.fund_id) == ("docA:1", "docA", "docA.pdf", "fundA")
    assert r.text == BODIES["docA"][1]
    assert r.page_number == 1 and r.chunk_index == 1
