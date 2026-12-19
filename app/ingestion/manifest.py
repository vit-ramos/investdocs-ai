"""Document manifest: which public fund PDFs the project ingests, and a lock of what was fetched."""

import json
import re
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.schemas import DocType, DocumentMeta

_CNPJ_RE = re.compile(r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}")
_SLUG_RE = re.compile(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*")
_HTTP_URL_RE = re.compile(r"https?://\S+")
_W1 = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
_W2 = (6, *_W1)

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _check_digit(digits: list[int], weights: tuple[int, ...]) -> int:
    rest = sum(d * w for d, w in zip(digits, weights, strict=True)) % 11
    return 0 if rest < 2 else 11 - rest


def is_valid_cnpj(value: str) -> bool:
    """Return True if ``value`` looks like 00.000.000/0000-00 and its check digits are valid."""
    if not _CNPJ_RE.fullmatch(value):
        return False
    digits = [int(c) for c in re.sub(r"\D", "", value)]
    if len(set(digits)) == 1:
        return False
    first = _check_digit(digits[:12], _W1)
    second = _check_digit([*digits[:12], first], _W2)
    return digits[12:] == [first, second]


class ManifestEntry(BaseModel):
    """One public document of one fund."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str
    fund_id: str
    fund_name: NonEmptyStr
    cnpj: str
    manager: NonEmptyStr
    doc_type: DocType
    source_url: str
    reference_date: date | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def _check_fields(self) -> Self:
        if not _SLUG_RE.fullmatch(self.doc_id):
            raise ValueError(f"doc_id must be a lowercase slug, got {self.doc_id!r}")
        if not _SLUG_RE.fullmatch(self.fund_id):
            raise ValueError(f"fund_id must be a lowercase slug, got {self.fund_id!r}")
        if not is_valid_cnpj(self.cnpj):
            raise ValueError(f"invalid CNPJ: {self.cnpj!r} (expected 00.000.000/0000-00)")
        if not _HTTP_URL_RE.fullmatch(self.source_url):
            raise ValueError("source_url must be an http(s) URL")
        return self

    @property
    def filename(self) -> str:
        """File name under the raw directory, derived from ``doc_id``."""
        return f"{self.doc_id}.pdf"

    def to_document_meta(self, sha256: str) -> DocumentMeta:
        """Build the ingestion metadata for this entry once the file hash is known."""
        return DocumentMeta(
            doc_id=self.doc_id,
            fund_id=self.fund_id,
            fund_name=self.fund_name,
            doc_type=self.doc_type,
            source_url=self.source_url,
            filename=self.filename,
            reference_date=self.reference_date,
            sha256=sha256,
        )


class Manifest(BaseModel):
    """The full list of documents, with unique ``doc_id`` and ``filename``."""

    documents: list[ManifestEntry]

    @model_validator(mode="after")
    def _check_unique(self) -> Self:
        for attr in ("doc_id", "filename"):
            seen: set[str] = set()
            for entry in self.documents:
                value = getattr(entry, attr)
                if value in seen:
                    raise ValueError(f"duplicate {attr}: {value!r}")
                seen.add(value)
        return self

    def get(self, doc_id: str) -> ManifestEntry:
        """Return the entry with ``doc_id`` or raise ``KeyError``."""
        for entry in self.documents:
            if entry.doc_id == doc_id:
                return entry
        raise KeyError(doc_id)


def load_manifest(path: str | Path) -> Manifest:
    """Read and validate a YAML manifest file."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return Manifest.model_validate(data)


class LockEntry(BaseModel):
    """What was downloaded for one document."""

    sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    bytes: int = Field(ge=0)
    downloaded_at: datetime


Lock = dict[str, LockEntry]


def load_lock(path: str | Path) -> Lock:
    """Read the lock file; a missing file means nothing was downloaded yet."""
    p = Path(path)
    if not p.exists():
        return {}
    raw = json.loads(p.read_text(encoding="utf-8"))
    return {doc_id: LockEntry.model_validate(v) for doc_id, v in raw.items()}


def save_lock(path: str | Path, lock: Lock) -> None:
    """Write the lock file atomically with stable key order."""
    p = Path(path)
    payload = {k: lock[k].model_dump(mode="json") for k in sorted(lock)}
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)


def utc_now() -> datetime:
    """Current time as an aware UTC datetime (seconds precision)."""
    return datetime.now(UTC).replace(microsecond=0)
