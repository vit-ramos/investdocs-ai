"""Download a PDF from an http(s) URL to a local file, with size and header checks."""

from pathlib import Path

import httpx

USER_AGENT = "investdocs-ai/0.1"
MAX_PDF_BYTES = 50 * 1024 * 1024
_TIMEOUT = httpx.Timeout(60.0, connect=15.0)


class FetchError(Exception):
    """The URL could not be downloaded or did not return a PDF."""


async def fetch_pdf(
    url: str,
    dest: Path,
    *,
    max_bytes: int = MAX_PDF_BYTES,
    transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    """Stream ``url`` into ``dest`` and return the number of bytes written.

    Raises:
        FetchError: on non-http(s) URL, HTTP error, oversized body or a body that is not a PDF.
    """
    if not url.startswith(("http://", "https://")):
        raise FetchError("only http(s) URLs are accepted")
    size = 0
    try:
        async with (
            httpx.AsyncClient(
                timeout=_TIMEOUT,
                follow_redirects=True,
                headers={"User-Agent": USER_AGENT},
                transport=transport,
            ) as client,
            client.stream("GET", url) as resp,
        ):
            if resp.status_code != 200:
                raise FetchError(f"HTTP {resp.status_code} from {url}")
            with dest.open("wb") as fh:
                async for block in resp.aiter_bytes():
                    if size == 0 and not block.startswith(b"%PDF"):
                        raise FetchError("response is not a PDF")
                    size += len(block)
                    if size > max_bytes:
                        raise FetchError(f"file larger than {max_bytes} bytes")
                    fh.write(block)
    except httpx.HTTPError as exc:
        raise FetchError(f"could not download {url}: {exc}") from exc
    if size == 0:
        raise FetchError("empty response")
    return size
