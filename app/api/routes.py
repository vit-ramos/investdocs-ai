"""HTTP routes: health, funds, ask and (admin) ingest."""

import tempfile
from datetime import date
from pathlib import Path
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.datastructures import UploadFile

from app.agent.base import Answerer
from app.api.deps import (
    get_answerer,
    get_embedder,
    get_session_factory,
    get_tracer,
    require_admin,
)
from app.api.rate_limit import limit_ask
from app.api.ssrf import PublicPDFTransport
from app.core.interfaces import EmbeddingClient
from app.core.logging import get_logger, get_request_id
from app.core.repository import Repository
from app.core.schemas import AskRequest, AskResponse, DocType, DocumentMeta
from app.core.tracing import Tracer
from app.ingestion.fetch import MAX_PDF_BYTES, FetchError, fetch_pdf
from app.ingestion.parser import PDFParseError
from app.ingestion.pipeline import IngestionError, sha256_file
from app.ingestion.pipeline import ingest_file as run_ingest

logger = get_logger(__name__)
router = APIRouter()

SessionFactoryDep = Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)]


@router.get("/health")
async def health(session_factory: SessionFactoryDep) -> JSONResponse:
    try:
        async with session_factory() as session:
            await session.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001 - any DB failure means "degraded"
        logger.warning("health_db_error", error=str(exc))
        return JSONResponse(
            {"status": "degraded", "database": "error"},
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return JSONResponse({"status": "ok", "database": "ok"})


class FundOut(BaseModel):
    fund_id: str
    fund_name: str


@router.get("/funds")
async def list_funds(session_factory: SessionFactoryDep) -> list[FundOut]:
    async with session_factory() as session:
        funds = await Repository(session).list_funds()
    return [FundOut(fund_id=fid, fund_name=name) for fid, name in funds]


@router.post("/ask", dependencies=[Depends(limit_ask)])
async def ask(
    body: AskRequest,
    answerer: Annotated[Answerer, Depends(get_answerer)],
    tracer: Annotated[Tracer, Depends(get_tracer)],
) -> AskResponse:
    with tracer.start_trace(
        "ask",
        input={"question": body.question, "fund_ids": body.fund_ids},
        metadata={"request_id": get_request_id()},
    ) as trace:
        response = await answerer.answer(body.question, body.fund_ids)
        trace.update(
            output={
                "answer": response.answer,
                "refused": response.refused,
                "citations": len(response.citations),
            }
        )
        if trace.trace_id:
            response = response.model_copy(update={"trace_id": trace.trace_id})
        return response


class IngestRequest(BaseModel):
    """Metadata of a document to ingest. With JSON, ``source_url`` is also downloaded."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    doc_id: str
    fund_id: str
    fund_name: str
    doc_type: DocType
    source_url: str
    reference_date: date | None = None


class IngestResponse(BaseModel):
    doc_id: str
    status: str
    pages: int
    chunks: int
    tokens: int


def _validate_meta(data: dict[str, Any]) -> IngestRequest:
    try:
        return IngestRequest.model_validate(data)
    except ValidationError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()),
        ) from exc


async def _save_upload(upload: UploadFile, dest: Path) -> None:
    size = 0
    with dest.open("wb") as fh:  # noqa: ASYNC230 - small sequential writes to a temp file
        while block := await upload.read(1 << 16):
            if size == 0 and not block.startswith(b"%PDF"):
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, "uploaded file is not a PDF"
                )
            size += len(block)
            if size > MAX_PDF_BYTES:
                raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "file too large")
            fh.write(block)
    if size == 0:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "uploaded file is empty")


@router.post(
    "/ingest",
    dependencies=[Depends(require_admin)],
    openapi_extra={
        "requestBody": {
            "content": {
                "application/json": {"schema": IngestRequest.model_json_schema()},
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["file", *IngestRequest.model_json_schema()["required"]],
                        "properties": {
                            "file": {"type": "string", "format": "binary"},
                            **IngestRequest.model_json_schema()["properties"],
                        },
                    }
                },
            }
        }
    },
)
async def ingest(
    request: Request,
    session_factory: SessionFactoryDep,
    embedder: Annotated[EmbeddingClient, Depends(get_embedder)],
) -> IngestResponse:
    """Ingest a PDF sent as multipart ``file`` + metadata fields, or JSON metadata whose
    ``source_url`` is downloaded."""
    content_type = request.headers.get("content-type", "")
    with tempfile.TemporaryDirectory(prefix="investdocs-ingest-") as tmp:
        if content_type.startswith("multipart/form-data"):
            form = await request.form()
            upload = form.get("file")
            if not isinstance(upload, UploadFile):
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "missing 'file' field")
            meta_in = _validate_meta({k: v for k, v in form.items() if k != "file" and v != ""})
            path = Path(tmp) / f"{meta_in.doc_id}.pdf"
            await _save_upload(upload, path)
        elif content_type.startswith("application/json"):
            try:
                payload = await request.json()
            except ValueError as exc:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid JSON body") from exc
            if not isinstance(payload, dict):
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "expected an object")
            meta_in = _validate_meta(payload)
            path = Path(tmp) / f"{meta_in.doc_id}.pdf"
            try:
                await fetch_pdf(meta_in.source_url, path, transport=PublicPDFTransport())
            except httpx.InvalidURL as exc:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, "URL de origem inválida."
                ) from exc
            except FetchError as exc:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        else:
            raise HTTPException(
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                "send multipart/form-data with a file or application/json with source_url",
            )

        try:
            meta = DocumentMeta(
                **meta_in.model_dump(), filename=path.name, sha256=sha256_file(path)
            )
            result = await run_ingest(
                path, meta, session_factory=session_factory, embedder=embedder
            )
        except (ValidationError, PDFParseError) as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        except IngestionError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc

    return IngestResponse(
        doc_id=result.doc_id,
        status=result.status.value,
        pages=result.pages,
        chunks=result.chunks,
        tokens=result.tokens,
    )
