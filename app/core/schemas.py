"""Domain schemas shared across ingestion, retrieval, agent and API layers."""

import re
from datetime import date
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

_SHA256_RE = re.compile(r"[0-9a-f]{64}")
_HTTP_URL_RE = re.compile(r"https?://\S+")

PageNumber = Annotated[int, Field(ge=1)]
NonEmptyStr = Annotated[str, StringConstraints(min_length=1)]


class DocType(StrEnum):
    """Kind of fund document."""

    lamina = "lamina"
    regulamento = "regulamento"
    informe_mensal = "informe_mensal"
    outro = "outro"


class DocumentMeta(BaseModel):
    """Metadata of an ingested document."""

    doc_id: str
    fund_id: str
    fund_name: str
    doc_type: DocType
    # Plain str validated as http(s): HttpUrl would normalize values (e.g. add a trailing
    # slash) and is not a str, which complicates JSON/DB roundtrips.
    source_url: str
    filename: str
    reference_date: date | None = None
    sha256: str

    @model_validator(mode="after")
    def _check_fields(self) -> Self:
        if not _SHA256_RE.fullmatch(self.sha256):
            raise ValueError("sha256 must be 64 lowercase hex characters")
        if not _HTTP_URL_RE.fullmatch(self.source_url):
            raise ValueError("source_url must be an http(s) URL")
        return self


class Page(BaseModel):
    """Extracted text of a single PDF page (1-based)."""

    model_config = ConfigDict(frozen=True)

    page_number: PageNumber
    text: str


class Chunk(BaseModel):
    """A piece of text from one page of a document."""

    model_config = ConfigDict(frozen=True)

    chunk_id: str
    doc_id: str
    page_number: PageNumber
    chunk_index: int = Field(ge=0)
    text: NonEmptyStr
    token_count: int = Field(ge=0)


class RetrievedChunk(Chunk):
    """A chunk returned by a retriever, with its score and document metadata."""

    score: float
    retriever: Literal["vector", "bm25", "hybrid", "rerank"]
    filename: str
    fund_id: str


class Citation(BaseModel):
    """A source reference supporting an answer."""

    model_config = ConfigDict(frozen=True)

    doc: str
    page: PageNumber
    snippet: str


class AskRequest(BaseModel):
    """Body of POST /ask."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=1000)
    fund_ids: list[str] | None = None


class AskResponse(BaseModel):
    """Response of POST /ask."""

    answer: str
    citations: list[Citation] = Field(default_factory=list)
    refused: bool = False
    trace_id: str | None = None


class GoldenItem(BaseModel):
    """One question of the evaluation golden set."""

    id: str
    question: str
    expected_answer: str
    fund_id: str | None = None
    doc: str | None = None
    pages: list[PageNumber] = Field(default_factory=list)
    kind: Literal["factual", "comparison", "calc", "adversarial"]

    @model_validator(mode="after")
    def _require_source_unless_adversarial(self) -> Self:
        if self.kind != "adversarial" and (not self.doc or not self.pages):
            raise ValueError("non-adversarial items require `doc` and at least one page")
        return self
