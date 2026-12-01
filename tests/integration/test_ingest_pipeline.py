import asyncio
from datetime import date
from pathlib import Path

import pytest
import yaml
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.db import ChunkRow, DocumentRow, create_session_factory
from app.core.fakes import FakeEmbeddingClient
from app.core.schemas import DocType, DocumentMeta
from app.ingestion.__main__ import main
from app.ingestion.pipeline import IngestionError, IngestStatus, ingest_file, sha256_file
from tests.ingestion.pdf_factory import make_pdf

pytestmark = pytest.mark.integration

PAGES = [
    ["A taxa de administração é de 0,5% ao ano.", "O fundo busca acompanhar o CDI."],
    ["O resgate é cotizado em D+0 e pago em D+0."],
    ["Não há taxa de performance."],
]


def meta_for(path: Path, doc_id: str = "fundo-x_lamina") -> DocumentMeta:
    return DocumentMeta(
        doc_id=doc_id,
        fund_id="fundo-x",
        fund_name="Fundo X",
        doc_type=DocType.lamina,
        source_url="https://example.com/x.pdf",
        filename=path.name,
        reference_date=date(2026, 10, 31),
        sha256=sha256_file(path),
    )


@pytest.fixture
async def factory(db_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    async with db_engine.begin() as conn:
        await conn.execute(text("TRUNCATE TABLE chunks, documents CASCADE"))
    return create_session_factory(db_engine)


async def counts(factory) -> tuple[int, int]:
    async with factory() as s:
        docs = await s.scalar(select(func.count()).select_from(DocumentRow))
        chunks = await s.scalar(select(func.count()).select_from(ChunkRow))
    return docs, chunks


async def test_ingest_then_rerun_is_idempotent(tmp_path: Path, factory):
    pdf = make_pdf(tmp_path / "x.pdf", PAGES)
    embedder = FakeEmbeddingClient()

    first = await ingest_file(pdf, meta_for(pdf), session_factory=factory, embedder=embedder)
    assert first.status is IngestStatus.created
    assert (first.pages, first.chunks) == (3, 3)
    assert first.tokens > 0
    assert await counts(factory) == (1, 3)

    second = await ingest_file(pdf, meta_for(pdf), session_factory=factory, embedder=embedder)
    assert second.status is IngestStatus.skipped
    assert len(embedder.batches) == 1  # nothing re-embedded
    assert await counts(factory) == (1, 3)


async def test_new_version_replaces_chunks(tmp_path: Path, factory):
    v1 = make_pdf(tmp_path / "v1.pdf", PAGES)
    v2 = make_pdf(tmp_path / "v2.pdf", [["Versão nova: taxa de administração de 0,4%."]])
    embedder = FakeEmbeddingClient()
    await ingest_file(v1, meta_for(v1), session_factory=factory, embedder=embedder)

    result = await ingest_file(v2, meta_for(v2), session_factory=factory, embedder=embedder)
    assert result.status is IngestStatus.replaced
    assert await counts(factory) == (1, 1)
    async with factory() as s:
        doc = await s.get(DocumentRow, "fundo-x_lamina")
        chunk_text = await s.scalar(select(ChunkRow.text))
    assert doc.sha256 == sha256_file(v2)
    assert "0,4%" in chunk_text


async def test_same_file_under_other_doc_id_is_rejected(tmp_path: Path, factory):
    pdf = make_pdf(tmp_path / "x.pdf", PAGES)
    await ingest_file(pdf, meta_for(pdf), session_factory=factory, embedder=FakeEmbeddingClient())
    with pytest.raises(IngestionError, match="already ingested"):
        await ingest_file(
            pdf, meta_for(pdf, "outro"), session_factory=factory, embedder=FakeEmbeddingClient()
        )
    assert await counts(factory) == (1, 3)


async def test_embedding_failure_leaves_db_untouched(tmp_path: Path, factory):
    v1 = make_pdf(tmp_path / "v1.pdf", PAGES)
    v2 = make_pdf(tmp_path / "v2.pdf", [["Outra versão."]])
    await ingest_file(v1, meta_for(v1), session_factory=factory, embedder=FakeEmbeddingClient())

    class Broken(FakeEmbeddingClient):
        async def embed(self, texts):
            raise RuntimeError("API down")

    with pytest.raises(RuntimeError):
        await ingest_file(v2, meta_for(v2), session_factory=factory, embedder=Broken())
    assert await counts(factory) == (1, 3)
    async with factory() as s:
        assert (await s.get(DocumentRow, "fundo-x_lamina")).sha256 == sha256_file(v1)


async def test_cli_end_to_end(tmp_path: Path, factory, capsys: pytest.CaptureFixture[str]):
    raw = tmp_path / "raw"
    raw.mkdir()
    make_pdf(raw / "fundo-x_lamina.pdf", PAGES)
    entry = {
        "doc_id": "fundo-x_lamina",
        "fund_id": "fundo-x",
        "fund_name": "Fundo X",
        "cnpj": "45.278.833/0001-57",
        "manager": "Gestora X",
        "doc_type": "lamina",
        "source_url": "https://example.com/x.pdf",
    }
    missing = entry | {"doc_id": "fundo-x_regulamento", "doc_type": "regulamento"}
    manifest = tmp_path / "manifest.yaml"
    manifest.write_text(yaml.safe_dump({"documents": [entry, missing]}), encoding="utf-8")
    args = ["--manifest", str(manifest), "--raw-dir", str(raw), "--fake-embeddings"]

    # main() runs its own event loop, so call it from a worker thread.
    assert await asyncio.to_thread(main, args) == 1  # the regulamento file is missing
    out = capsys.readouterr().out
    assert "docs: 1 ingested, 0 skipped, 1 failed" in out
    assert "file not found" in out

    args_one = [*args, "--only", "fundo-x_lamina"]
    assert await asyncio.to_thread(main, args_one) == 0
    assert "docs: 0 ingested, 1 skipped, 0 failed" in capsys.readouterr().out
    assert await counts(factory) == (1, 3)
