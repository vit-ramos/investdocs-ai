"""Download the PDFs listed in the manifest into ``data/raw`` (idempotent).

Usage:
    python -m scripts.download_docs --manifest data/manifest.yaml --out data/raw \
        [--source release|origin] [--release-tag TAG] [--only DOC_ID] [--dry-run] [--force]

The lock file ``manifest.lock.json`` lives next to the manifest and records the sha256, size
and download time of each file. A document is skipped when the file exists and its hash
matches the lock. Downloads must match the lock unless `--source origin --update-lock`
is explicitly requested.
"""

import argparse
import hashlib
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Literal
from urllib.parse import quote

import httpx

from app.ingestion.manifest import (
    LockEntry,
    ManifestEntry,
    load_lock,
    load_manifest,
    save_lock,
    utc_now,
)

USER_AGENT = "investdocs-ai/0.1"
MAX_BYTES = 50 * 1024 * 1024
TIMEOUT = httpx.Timeout(60.0, connect=15.0)
CHUNK = 64 * 1024
RELEASE_BASE_URL = "https://github.com/vit-ramos/investdocs-ai/releases/download"
DEFAULT_RELEASE_TAG = "corpus-2026-12"


class DownloadError(Exception):
    """A document could not be downloaded or failed validation."""


def sha256_file(path: Path) -> str:
    """Return the hex sha256 of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()


def make_client() -> httpx.Client:
    """HTTP client with a generic User-Agent, redirects and timeouts."""
    return httpx.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=TIMEOUT)


def is_up_to_date(entry: ManifestEntry, out_dir: Path, lock: dict[str, LockEntry]) -> bool:
    """True if the file exists and its sha256 matches the lock."""
    path = out_dir / entry.filename
    locked = lock.get(entry.doc_id)
    return locked is not None and path.is_file() and sha256_file(path) == locked.sha256


def fetch_pdf(
    client: httpx.Client, url: str, dest: Path, *, expected_sha256: str | None
) -> tuple[str, int]:
    """Stream ``url`` to ``dest`` atomically; return ``(sha256, size)``.

    Raises DownloadError without replacing dest when the request or PDF validation fails.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    size = 0
    tmp_path: Path | None = None
    try:
        with client.stream("GET", url) as resp:
            if resp.status_code != 200:
                raise DownloadError(f"HTTP {resp.status_code} for {url}")
            with tempfile.NamedTemporaryFile(
                dir=dest.parent, prefix=dest.name + ".", suffix=".part", delete=False
            ) as tmp:
                tmp_path = Path(tmp.name)
                for chunk in resp.iter_bytes(CHUNK):
                    if size == 0 and not chunk.startswith(b"%PDF"):
                        raise DownloadError(f"content is not a PDF (no %PDF header): {url}")
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise DownloadError(f"file larger than {MAX_BYTES} bytes: {url}")
                    h.update(chunk)
                    tmp.write(chunk)
        if size == 0:
            raise DownloadError(f"empty response: {url}")
        sha = h.hexdigest()
        if expected_sha256 is not None and sha != expected_sha256:
            raise DownloadError(
                f"SHA-256 mismatch (document drift): expected {expected_sha256}, got {sha}. "
                "Verify the document edition before updating the manifest and lock."
            )
        tmp_path.replace(dest)
        tmp_path = None
        return sha, size
    except httpx.HTTPError as exc:
        raise DownloadError(f"request failed for {url}: {exc}") from exc
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def remote_size(client: httpx.Client, url: str) -> int | None:
    """Best-effort size via HEAD (None when unavailable)."""
    try:
        resp = client.head(url)
        if resp.status_code == 200 and "content-length" in resp.headers:
            return int(resp.headers["content-length"])
    except (httpx.HTTPError, ValueError):
        pass
    return None


def run(
    manifest_path: Path,
    out_dir: Path,
    *,
    only: str | None = None,
    dry_run: bool = False,
    force: bool = False,
    source: Literal["release", "origin"] = "release",
    release_tag: str = DEFAULT_RELEASE_TAG,
    update_lock: bool = False,
    client: httpx.Client | None = None,
    lock_path: Path | None = None,
) -> int:
    """Download documents; return the process exit code (0 ok, 1 if any failed)."""
    if update_lock and source != "origin":
        print("error: --update-lock requires --source origin", file=sys.stderr)
        return 2
    manifest = load_manifest(manifest_path)
    entries = manifest.documents
    if only is not None:
        try:
            entries = [manifest.get(only)]
        except KeyError:
            print(f"error: unknown doc_id {only!r}", file=sys.stderr)
            return 2
    lock_path = lock_path or manifest_path.with_name("manifest.lock.json")
    lock = load_lock(lock_path)
    own_client = client is None
    client = client or make_client()
    counts = {"downloaded": 0, "skipped": 0, "failed": 0, "planned": 0}
    try:
        for entry in entries:
            if not force and is_up_to_date(entry, out_dir, lock):
                counts["skipped"] += 1
                print(f"skip     {entry.doc_id} (up to date)")
                continue
            url = entry.source_url
            if source == "release":
                url = f"{RELEASE_BASE_URL}/{quote(release_tag, safe='')}/{entry.filename}"
            if dry_run:
                size = remote_size(client, url)
                size_txt = f"{size / 1024:.0f} KB" if size is not None else "size unknown"
                counts["planned"] += 1
                print(f"would download {entry.doc_id} -> {entry.filename} ({size_txt})")
                continue
            try:
                locked = lock.get(entry.doc_id)
                expected_sha256 = None
                if not update_lock:
                    if locked is None:
                        raise DownloadError("missing lock entry; verify the manifest and lock")
                    expected_sha256 = locked.sha256
                sha, size = fetch_pdf(
                    client,
                    url,
                    out_dir / entry.filename,
                    expected_sha256=expected_sha256,
                )
            except DownloadError as exc:
                counts["failed"] += 1
                print(f"FAILED   {entry.doc_id}: {exc}", file=sys.stderr)
                continue
            if update_lock and (locked is None or locked.sha256 != sha or locked.bytes != size):
                lock[entry.doc_id] = LockEntry(sha256=sha, bytes=size, downloaded_at=utc_now())
                save_lock(lock_path, lock)
            counts["downloaded"] += 1
            print(f"download {entry.doc_id} ({size / 1024:.0f} KB, sha256 {sha[:12]})")
    finally:
        if own_client:
            client.close()
    parts = [f"{k}={v}" for k, v in counts.items() if v or k == "downloaded"]
    print(f"summary: {len(entries)} document(s): " + ", ".join(parts))
    return 1 if counts["failed"] else 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Download manifest PDFs into data/raw.")
    parser.add_argument("--manifest", type=Path, default=Path("data/manifest.yaml"))
    parser.add_argument("--out", type=Path, default=Path("data/raw"))
    parser.add_argument("--only", metavar="DOC_ID", help="download a single document")
    parser.add_argument("--dry-run", action="store_true", help="list what would be downloaded")
    parser.add_argument("--force", action="store_true", help="download even if up to date")
    parser.add_argument("--source", choices=("release", "origin"), default="release")
    parser.add_argument("--release-tag", default=DEFAULT_RELEASE_TAG)
    parser.add_argument(
        "--update-lock", action="store_true", help="accept new checksums from the origin"
    )
    args = parser.parse_args(argv)
    return run(
        args.manifest,
        args.out,
        only=args.only,
        dry_run=args.dry_run,
        force=args.force,
        source=args.source,
        release_tag=args.release_tag,
        update_lock=args.update_lock,
    )


if __name__ == "__main__":
    sys.exit(main())
