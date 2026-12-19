"""Ingest the manifest documents into the database.

Usage:
    python -m app.ingestion --manifest data/manifest.yaml [--raw-dir data/raw] \
        [--only DOC_ID] [--fake-embeddings]

Each file in ``--raw-dir`` is hashed and checked against ``manifest.lock.json`` (a mismatch
is a warning: the file on disk is what gets ingested). Ends with a summary of documents,
pages, chunks, tokens and the estimated embedding cost. Exits with 1 if any document failed.
"""

import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path

from app.core.config import Settings, get_settings
from app.core.db import create_engine, create_session_factory
from app.core.fakes import FakeEmbeddingClient
from app.core.interfaces import EmbeddingClient
from app.core.logging import configure_logging
from app.core.providers import embedding_model_name
from app.ingestion.manifest import ManifestEntry, load_lock, load_manifest
from app.ingestion.parser import PDFParseError
from app.ingestion.pipeline import (
    IngestionError,
    IngestResult,
    IngestStatus,
    estimate_embedding_cost,
    ingest_file,
    sha256_file,
)


def _build_embedder(settings: Settings, fake: bool) -> EmbeddingClient:
    if fake:
        return FakeEmbeddingClient(dim=settings.embedding_dim)
    from app.core.providers import ProviderConfigError, build_embedding_client

    try:
        return build_embedding_client(settings, batch_size=100)
    except ProviderConfigError as exc:
        raise SystemExit(f"{exc} (or use --fake-embeddings for a dry local run)") from exc


def _select(entries: list[ManifestEntry], only: str | None) -> list[ManifestEntry]:
    if only is None:
        return entries
    selected = [e for e in entries if e.doc_id == only]
    if not selected:
        raise SystemExit(f"doc_id not in manifest: {only}")
    return selected


def format_summary(
    results: list[IngestResult], failures: dict[str, str], model: str, fake: bool
) -> str:
    """Human-readable table plus totals."""
    lines = [f"{'doc_id':<45} {'status':<9} {'pages':>5} {'chunks':>6} {'tokens':>8}"]
    for r in results:
        lines.append(f"{r.doc_id:<45} {r.status.value:<9} {r.pages:>5} {r.chunks:>6} {r.tokens:>8}")
    for doc_id, error in failures.items():
        lines.append(f"{doc_id:<45} {'FAILED':<9} {error}")

    ingested = [r for r in results if r.status is not IngestStatus.skipped]
    tokens = sum(r.tokens for r in ingested)
    skipped = len(results) - len(ingested)
    lines.append("")
    lines.append(
        f"docs: {len(ingested)} ingested, {skipped} skipped, {len(failures)} failed | "
        f"pages: {sum(r.pages for r in ingested)} | chunks: {sum(r.chunks for r in ingested)} | "
        f"tokens: {tokens}"
    )
    if fake:
        lines.append("embeddings: fake (no cost)")
    else:
        cost = estimate_embedding_cost(tokens, model)
        cost_str = "unknown price" if cost is None else f"~US$ {cost:.4f}"
        lines.append(f"embeddings: {model}, {cost_str}")
    return "\n".join(lines)


async def run(args: argparse.Namespace) -> int:
    settings = get_settings()
    manifest = load_manifest(args.manifest)
    lock = load_lock(args.manifest.parent / "manifest.lock.json")
    entries = _select(manifest.documents, args.only)
    embedder = _build_embedder(settings, args.fake_embeddings)

    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    results: list[IngestResult] = []
    failures: dict[str, str] = {}
    try:
        for entry in entries:
            path = args.raw_dir / entry.filename
            try:
                if not path.is_file():
                    raise IngestionError(f"file not found: {path} (run scripts.download_docs)")
                sha = sha256_file(path)
                locked = lock.get(entry.doc_id)
                if locked is not None and locked.sha256 != sha:
                    print(
                        f"warning: {entry.doc_id} differs from manifest.lock.json",
                        file=sys.stderr,
                    )
                results.append(
                    await ingest_file(
                        path,
                        entry.to_document_meta(sha),
                        session_factory=session_factory,
                        embedder=embedder,
                    )
                )
            except (IngestionError, PDFParseError) as exc:
                failures[entry.doc_id] = str(exc)
    finally:
        await engine.dispose()

    print(format_summary(results, failures, embedding_model_name(settings), args.fake_embeddings))
    return 1 if failures else 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest manifest PDFs into the database.")
    parser.add_argument("--manifest", type=Path, default=Path("data/manifest.yaml"))
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw"))
    parser.add_argument("--only", metavar="DOC_ID", help="ingest a single document")
    parser.add_argument(
        "--fake-embeddings",
        action="store_true",
        help="use deterministic fake embeddings (no API key, no cost; search quality is nil)",
    )
    args = parser.parse_args(argv)
    configure_logging(get_settings().log_level)
    return asyncio.run(run(args))


if __name__ == "__main__":
    sys.exit(main())
