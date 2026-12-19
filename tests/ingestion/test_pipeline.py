import hashlib
from datetime import date
from pathlib import Path

import pytest

from app.core.fakes import FakeEmbeddingClient
from app.core.schemas import DocType, DocumentMeta
from app.ingestion.__main__ import format_summary, main
from app.ingestion.pipeline import (
    IngestionError,
    IngestResult,
    IngestStatus,
    estimate_embedding_cost,
    ingest_file,
    sha256_file,
)
from tests.ingestion.pdf_factory import make_pdf


def make_meta(sha: str) -> DocumentMeta:
    return DocumentMeta(
        doc_id="doc",
        fund_id="fund",
        fund_name="Fundo",
        doc_type=DocType.lamina,
        source_url="https://example.com/a.pdf",
        filename="doc.pdf",
        reference_date=date(2026, 10, 31),
        sha256=sha,
    )


def test_estimate_embedding_cost():
    assert estimate_embedding_cost(1_000_000, "text-embedding-3-small") == pytest.approx(0.02)
    assert estimate_embedding_cost(0, "text-embedding-3-large") == 0
    assert estimate_embedding_cost(10, "unknown-model") is None


def test_sha256_file(tmp_path: Path):
    f = tmp_path / "x.bin"
    f.write_bytes(b"abc" * 100_000)
    assert sha256_file(f) == hashlib.sha256(b"abc" * 100_000).hexdigest()


async def test_hash_mismatch_fails_before_touching_db(tmp_path: Path):
    pdf = make_pdf(tmp_path / "doc.pdf", [["Texto qualquer."]])

    def no_db():
        raise AssertionError("database must not be opened")

    with pytest.raises(IngestionError, match="differs from metadata"):
        await ingest_file(
            pdf, make_meta("0" * 64), session_factory=no_db, embedder=FakeEmbeddingClient()
        )


def test_format_summary_totals_ignore_skipped():
    results = [
        IngestResult("a", IngestStatus.created, pages=2, chunks=3, tokens=1_000_000),
        IngestResult("b", IngestStatus.skipped),
        IngestResult("c", IngestStatus.replaced, pages=1, chunks=1, tokens=500_000),
    ]
    out = format_summary(results, {"d": "file not found"}, "text-embedding-3-small", fake=False)
    assert "docs: 2 ingested, 1 skipped, 1 failed" in out
    assert "pages: 3 | chunks: 4 | tokens: 1500000" in out
    assert "~US$ 0.0300" in out
    assert "FAILED" in out and "file not found" in out
    assert "no cost" in format_summary(results, {}, "m", fake=True)


def test_cli_requires_api_key_without_fake(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    with pytest.raises(SystemExit, match="OPENAI_API_KEY"):
        main(["--manifest", "data/manifest.yaml"])


def test_cli_unknown_doc_id(monkeypatch: pytest.MonkeyPatch):
    with pytest.raises(SystemExit, match="not in manifest"):
        main(["--manifest", "data/manifest.yaml", "--only", "nope", "--fake-embeddings"])
