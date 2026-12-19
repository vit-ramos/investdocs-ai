from pathlib import Path

import httpx
import pytest

from app.ingestion.fetch import FetchError, fetch_pdf


def transport(status: int = 200, body: bytes = b"%PDF-1.4 ok") -> httpx.MockTransport:
    return httpx.MockTransport(lambda request: httpx.Response(status, content=body))


async def test_fetch_writes_file(tmp_path: Path):
    dest = tmp_path / "a.pdf"
    n = await fetch_pdf("https://example.com/a.pdf", dest, transport=transport())
    assert n == 11 and dest.read_bytes() == b"%PDF-1.4 ok"


@pytest.mark.parametrize(
    ("url", "tr", "match"),
    [
        ("file:///etc/passwd", transport(), "http"),
        ("https://x/a.pdf", transport(404), "HTTP 404"),
        ("https://x/a.pdf", transport(body=b"<html>"), "not a PDF"),
        ("https://x/a.pdf", transport(body=b""), "empty"),
    ],
)
async def test_fetch_errors(tmp_path: Path, url, tr, match):
    with pytest.raises(FetchError, match=match):
        await fetch_pdf(url, tmp_path / "a.pdf", transport=tr)


async def test_fetch_size_limit(tmp_path: Path):
    with pytest.raises(FetchError, match="larger"):
        await fetch_pdf("https://x/a.pdf", tmp_path / "a.pdf", max_bytes=5, transport=transport())
