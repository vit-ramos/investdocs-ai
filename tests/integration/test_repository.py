from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import EMBEDDING_DIM
from app.core.repository import Repository
from app.core.schemas import Chunk, DocType, DocumentMeta

pytestmark = pytest.mark.integration


def make_doc(doc_id="doc1", fund_id="fundA", sha="a" * 64, **kw) -> DocumentMeta:
    data = {
        "doc_id": doc_id,
        "fund_id": fund_id,
        "fund_name": "Fundo A",
        "doc_type": DocType.lamina,
        "source_url": "https://example.com/a.pdf",
        "filename": "a.pdf",
        "reference_date": date(2025, 1, 31),
        "sha256": sha,
    }
    return DocumentMeta(**(data | kw))


def make_chunk(i: int, doc_id="doc1", body="Rentabilidade do fundo de investimentos") -> Chunk:
    return Chunk(
        chunk_id=f"{doc_id}:{i}",
        doc_id=doc_id,
        page_number=1,
        chunk_index=i,
        text=body,
        token_count=5,
    )


def emb(x: float = 0.1) -> list[float]:
    return [x] * EMBEDDING_DIM


async def test_upsert_is_idempotent_and_updates(db_session: AsyncSession):
    repo = Repository(db_session)
    await repo.upsert_document(make_doc())
    await repo.upsert_document(make_doc())
    assert len(await repo.list_documents()) == 1

    await repo.upsert_document(make_doc(fund_name="Fundo A Renomeado", reference_date=None))
    got = await repo.get_document("doc1")
    assert got is not None
    assert got.fund_name == "Fundo A Renomeado"
    assert got.reference_date is None
    assert got.doc_type is DocType.lamina
    assert await repo.get_document("missing") is None


async def test_get_document_by_sha(db_session: AsyncSession):
    repo = Repository(db_session)
    doc = make_doc()
    await repo.upsert_document(doc)
    assert await repo.get_document_by_sha(doc.sha256) == doc
    assert await repo.get_document_by_sha("b" * 64) is None


async def test_insert_and_get_chunks_in_requested_order(db_session: AsyncSession):
    repo = Repository(db_session)
    await repo.upsert_document(make_doc())
    chunks = [make_chunk(i) for i in range(3)]
    await repo.insert_chunks(chunks, [emb(0.1 * (i + 1)) for i in range(3)])

    got = await repo.get_chunks_by_ids(["doc1:2", "doc1:0", "nope"])
    assert got == [chunks[2], chunks[0]]
    assert await repo.get_chunks_by_ids([]) == []


async def test_delete_chunks_returns_count(db_session: AsyncSession):
    repo = Repository(db_session)
    await repo.upsert_document(make_doc())
    await repo.insert_chunks([make_chunk(0), make_chunk(1)], [emb(), emb()])
    assert await repo.delete_chunks("doc1") == 2
    assert await repo.delete_chunks("doc1") == 0


async def test_deleting_document_cascades_to_chunks(db_session: AsyncSession):
    repo = Repository(db_session)
    await repo.upsert_document(make_doc())
    await repo.insert_chunks([make_chunk(0)], [emb()])
    await db_session.execute(text("DELETE FROM documents WHERE doc_id = 'doc1'"))
    assert await repo.get_chunks_by_ids(["doc1:0"]) == []


async def test_tsv_column_is_populated(db_session: AsyncSession):
    repo = Repository(db_session)
    await repo.upsert_document(make_doc())
    await repo.insert_chunks([make_chunk(0, body="Taxa de administração cobrada")], [emb()])
    matches = (
        await db_session.execute(
            text(
                "SELECT count(*) FROM chunks "
                "WHERE tsv @@ plainto_tsquery('portuguese', 'administrar')"
            )
        )
    ).scalar_one()
    assert matches == 1


async def test_list_funds_and_filter(db_session: AsyncSession):
    repo = Repository(db_session)
    await repo.upsert_document(make_doc("d1", "fundB", "1" * 64, fund_name="Fundo B"))
    await repo.upsert_document(make_doc("d2", "fundA", "2" * 64, fund_name="Fundo A"))
    await repo.upsert_document(make_doc("d3", "fundA", "3" * 64, fund_name="Fundo A"))

    assert await repo.list_funds() == [("fundA", "Fundo A"), ("fundB", "Fundo B")]
    assert [d.doc_id for d in await repo.list_documents("fundA")] == ["d2", "d3"]
    assert len(await repo.list_documents()) == 3


async def test_insert_chunks_validates_dimension_and_size(db_session: AsyncSession):
    repo = Repository(db_session)
    await repo.upsert_document(make_doc())
    with pytest.raises(ValueError, match="dimension"):
        await repo.insert_chunks([make_chunk(0)], [[0.1, 0.2]])
    with pytest.raises(ValueError, match="differ in size"):
        await repo.insert_chunks([make_chunk(0)], [])
