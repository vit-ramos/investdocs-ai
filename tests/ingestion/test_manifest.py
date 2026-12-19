"""Tests for the document manifest and the download script (no network)."""

import hashlib
import json
from datetime import date
from pathlib import Path

import httpx
import pytest
import yaml
from pydantic import ValidationError

from app.core.schemas import DocType
from app.ingestion.manifest import (
    LockEntry,
    Manifest,
    ManifestEntry,
    is_valid_cnpj,
    load_lock,
    load_manifest,
    save_lock,
    utc_now,
)
from scripts import download_docs

REAL_MANIFEST = Path(__file__).resolve().parents[2] / "data" / "manifest.yaml"
PDF_BYTES = b"%PDF-1.7\n" + b"x" * 200


def make_entry(**overrides) -> dict:
    data = {
        "doc_id": "trend-di_lamina_2026-11",
        "fund_id": "trend-di",
        "fund_name": "Trend DI",
        "cnpj": "45.278.833/0001-57",
        "manager": "XP",
        "doc_type": "lamina",
        "source_url": "https://example.com/a.pdf",
        "reference_date": "2026-11-30",
    }
    data.update(overrides)
    return data


def write_manifest(tmp_path: Path, entries: list[dict]) -> Path:
    path = tmp_path / "manifest.yaml"
    path.write_text(yaml.safe_dump({"documents": entries}), encoding="utf-8")
    return path


# --- manifest model -------------------------------------------------------------------------


def test_real_manifest_is_valid():
    manifest = load_manifest(REAL_MANIFEST)
    assert len(manifest.documents) >= 15
    for entry in manifest.documents:
        meta = entry.to_document_meta("0" * 64)
        assert meta.filename == f"{entry.doc_id}.pdf"
    assert {e.fund_id for e in manifest.documents} >= {"hglg11", "kncr11", "trend-di"}


def test_duplicate_doc_id_fails():
    entries = [make_entry(), make_entry()]
    with pytest.raises(ValidationError, match="duplicate doc_id"):
        Manifest.model_validate({"documents": entries})


@pytest.mark.parametrize(
    "cnpj", ["45278833000157", "45.278.833/0001-58", "00.000.000/0000-00", "4.278.833/0001-57"]
)
def test_invalid_cnpj_fails(cnpj):
    assert not is_valid_cnpj(cnpj)
    with pytest.raises(ValidationError, match="CNPJ"):
        ManifestEntry(**make_entry(cnpj=cnpj))


@pytest.mark.parametrize("bad", [{"source_url": "ftp://x/a.pdf"}, {"doc_id": "Bad ID"}])
def test_invalid_fields_fail(bad):
    with pytest.raises(ValidationError):
        ManifestEntry(**make_entry(**bad))


def test_to_document_meta():
    entry = ManifestEntry(**make_entry())
    meta = entry.to_document_meta("a" * 64)
    assert meta.doc_id == "trend-di_lamina_2026-11"
    assert meta.fund_id == "trend-di"
    assert meta.doc_type is DocType.lamina
    assert meta.filename == "trend-di_lamina_2026-11.pdf"
    assert meta.reference_date == date(2026, 11, 30)
    assert meta.sha256 == "a" * 64
    with pytest.raises(ValidationError):
        entry.to_document_meta("not-a-hash")


def test_lock_roundtrip(tmp_path):
    path = tmp_path / "manifest.lock.json"
    assert load_lock(path) == {}
    lock = {"b": LockEntry(sha256="1" * 64, bytes=3, downloaded_at=utc_now())}
    lock["a"] = LockEntry(sha256="2" * 64, bytes=5, downloaded_at=utc_now())
    save_lock(path, lock)
    assert list(json.loads(path.read_text())) == ["a", "b"]
    assert load_lock(path) == lock


# --- downloader -----------------------------------------------------------------------------


def make_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


def setup(tmp_path: Path, count: int = 1):
    entries = [
        make_entry(doc_id=f"fund_lamina_{i}", source_url=f"https://example.com/{i}.pdf")
        for i in range(count)
    ]
    return write_manifest(tmp_path, entries), tmp_path / "raw"


def test_download_success_writes_file_and_lock(tmp_path):
    manifest, out = setup(tmp_path)
    client = make_client(lambda req: httpx.Response(200, content=PDF_BYTES))
    code = download_docs.run(manifest, out, source="origin", update_lock=True, client=client)
    assert code == 0
    dest = out / "fund_lamina_0.pdf"
    assert dest.read_bytes() == PDF_BYTES
    assert list(out.glob("*.part")) == []
    lock = load_lock(tmp_path / "manifest.lock.json")
    assert lock["fund_lamina_0"].sha256 == hashlib.sha256(PDF_BYTES).hexdigest()
    assert lock["fund_lamina_0"].bytes == len(PDF_BYTES)


def test_non_pdf_is_rejected_and_not_written(tmp_path, capsys):
    manifest, out = setup(tmp_path)
    client = make_client(lambda req: httpx.Response(200, content=b"<html>login</html>"))
    code = download_docs.run(manifest, out, source="origin", update_lock=True, client=client)
    assert code == 1
    assert not (out / "fund_lamina_0.pdf").exists()
    assert list(out.glob("*")) == []
    assert not (tmp_path / "manifest.lock.json").exists()
    assert "not a PDF" in capsys.readouterr().err


def test_http_error_is_reported(tmp_path):
    manifest, out = setup(tmp_path)
    client = make_client(lambda req: httpx.Response(404))
    assert download_docs.run(manifest, out, source="origin", update_lock=True, client=client) == 1


def test_oversize_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(download_docs, "MAX_BYTES", 100)
    manifest, out = setup(tmp_path)
    client = make_client(lambda req: httpx.Response(200, content=PDF_BYTES))
    assert download_docs.run(manifest, out, source="origin", update_lock=True, client=client) == 1
    assert list(out.glob("*")) == []


def test_idempotent_via_lock(tmp_path):
    manifest, out = setup(tmp_path, count=2)
    calls: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(str(req.url))
        return httpx.Response(200, content=PDF_BYTES)

    assert (
        download_docs.run(
            manifest, out, source="origin", update_lock=True, client=make_client(handler)
        )
        == 0
    )
    assert len(calls) == 2
    assert download_docs.run(manifest, out, client=make_client(handler)) == 0
    assert len(calls) == 2  # nothing fetched the second time
    # a corrupted local file is re-downloaded
    (out / "fund_lamina_0.pdf").write_bytes(b"%PDF-corrupt")
    assert download_docs.run(manifest, out, client=make_client(handler)) == 0
    assert len(calls) == 3
    # --force re-downloads everything
    assert download_docs.run(manifest, out, force=True, client=make_client(handler)) == 0
    assert len(calls) == 5


def test_only_filters_one_document(tmp_path):
    manifest, out = setup(tmp_path, count=2)
    client = make_client(lambda req: httpx.Response(200, content=PDF_BYTES))
    assert (
        download_docs.run(
            manifest, out, only="fund_lamina_1", source="origin", update_lock=True, client=client
        )
        == 0
    )
    assert [p.name for p in out.glob("*.pdf")] == ["fund_lamina_1.pdf"]
    assert download_docs.run(manifest, out, only="nope", client=client) == 2


def test_dry_run_does_not_write(tmp_path, capsys):
    manifest, out = setup(tmp_path)

    def handler(req: httpx.Request) -> httpx.Response:
        assert req.method == "HEAD"
        return httpx.Response(200, headers={"content-length": "2048"})

    code = download_docs.run(manifest, out, dry_run=True, client=make_client(handler))
    assert code == 0
    assert not out.exists()
    assert not (tmp_path / "manifest.lock.json").exists()
    text = capsys.readouterr().out
    assert "would download fund_lamina_0" in text
    assert "2 KB" in text


def test_main_cli_dry_run(tmp_path, monkeypatch, capsys):
    manifest, out = setup(tmp_path)
    monkeypatch.setattr(
        download_docs, "make_client", lambda: make_client(lambda req: httpx.Response(405))
    )
    code = download_docs.main(
        ["--manifest", str(manifest), "--out", str(out), "--dry-run", "--only", "fund_lamina_0"]
    )
    assert code == 0
    assert "size unknown" in capsys.readouterr().out


def test_default_release_verifies_pin_without_changing_lock(tmp_path):
    manifest, out = setup(tmp_path)
    lock_path = tmp_path / "manifest.lock.json"
    save_lock(
        lock_path,
        {
            "fund_lamina_0": LockEntry(
                sha256=hashlib.sha256(PDF_BYTES).hexdigest(),
                bytes=len(PDF_BYTES),
                downloaded_at=utc_now(),
            )
        },
    )
    previous_lock = lock_path.read_bytes()

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "github.com":
            assert str(req.url) == (
                "https://github.com/vit-ramos/investdocs-ai/releases/download/"
                "corpus-2026-12/fund_lamina_0.pdf"
            )
            return httpx.Response(302, headers={"Location": "https://example.com/asset"})
        assert str(req.url) == "https://example.com/asset"
        return httpx.Response(200, content=PDF_BYTES)

    assert download_docs.run(manifest, out, client=make_client(handler)) == 0
    assert (out / "fund_lamina_0.pdf").read_bytes() == PDF_BYTES
    assert lock_path.read_bytes() == previous_lock


@pytest.mark.parametrize("source", ["origin", "release"])
def test_drift_keeps_existing_pdf_and_lock(tmp_path, capsys, source):
    manifest, out = setup(tmp_path)
    original = make_client(lambda req: httpx.Response(200, content=PDF_BYTES))
    assert download_docs.run(manifest, out, source="origin", update_lock=True, client=original) == 0
    old_lock = (tmp_path / "manifest.lock.json").read_bytes()
    changed_pdf = PDF_BYTES + b" changed"

    def handler(req: httpx.Request) -> httpx.Response:
        if source == "release":
            assert req.url.path.endswith("/snapshot-2/fund_lamina_0.pdf")
        else:
            assert str(req.url) == "https://example.com/0.pdf"
        return httpx.Response(200, content=changed_pdf)

    client = make_client(handler)
    assert (
        download_docs.run(
            manifest, out, source=source, release_tag="snapshot-2", force=True, client=client
        )
        == 1
    )
    assert "SHA-256 mismatch (document drift)" in capsys.readouterr().err
    assert (out / "fund_lamina_0.pdf").read_bytes() == PDF_BYTES
    assert (tmp_path / "manifest.lock.json").read_bytes() == old_lock
    assert list(out.glob("*.part")) == []

    if source == "origin":
        assert (
            download_docs.run(
                manifest, out, source=source, update_lock=True, force=True, client=client
            )
            == 0
        )
        assert (out / "fund_lamina_0.pdf").read_bytes() == changed_pdf
        assert load_lock(tmp_path / "manifest.lock.json")["fund_lamina_0"].sha256 == (
            hashlib.sha256(changed_pdf).hexdigest()
        )


def test_release_requires_lock_and_disallows_repinning(tmp_path, capsys):
    manifest, out = setup(tmp_path)

    def handler(req: httpx.Request) -> httpx.Response:
        pytest.fail(f"Unexpected request for {req.url}")

    client = make_client(handler)
    assert download_docs.run(manifest, out, client=client) == 1
    assert "missing lock entry" in capsys.readouterr().err
    assert download_docs.run(manifest, out, update_lock=True, client=client) == 2
    assert not out.exists()
