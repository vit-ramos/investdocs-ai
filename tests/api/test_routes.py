from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
import pytest

from app.agent.simple_rag import RAGAnswer, SimpleRAG
from app.api import routes
from app.api.deps import Container
from app.api.main import create_app
from app.core.config import Settings
from app.core.fakes import FakeEmbeddingClient, FakeLLMClient
from app.core.schemas import RetrievedChunk
from app.ingestion.pipeline import IngestResult, IngestStatus

ADMIN_KEY = "segredo-de-teste"


def chunk(cid: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=cid,
        doc_id="doc",
        page_number=3,
        chunk_index=0,
        text="O prazo de resgate é D+30.",
        token_count=8,
        score=0.8,
        retriever="hybrid",
        filename="fundo_regulamento.pdf",
        fund_id="fundo",
    )


class FakeRetriever:
    def __init__(self, chunks):
        self.chunks = chunks

    async def search(self, query, k, fund_ids=None):
        return self.chunks[:k]


class FakeSession:
    def __init__(self, fail: bool):
        self.fail = fail

    async def execute(self, *_args, **_kwargs):
        if self.fail:
            raise OSError("connection refused")
        return SimpleNamespace(all=lambda: [("fundo", "Fundo X")])


def fake_session_factory(fail: bool = False):
    @asynccontextmanager
    async def factory():
        yield FakeSession(fail)

    return factory


def make_client(llm_responses=(), chunks=None, db_fail=False) -> httpx.AsyncClient:
    container = Container(
        settings=Settings(admin_api_key=ADMIN_KEY),
        engine=None,  # type: ignore[arg-type]
        session_factory=fake_session_factory(db_fail),  # type: ignore[arg-type]
        _embedder=FakeEmbeddingClient(),
        _answerer=SimpleRAG(
            FakeRetriever(chunks if chunks is not None else [chunk("c1")]),
            FakeLLMClient(list(llm_responses)),
        ),
    )
    app = create_app(container=container)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


@pytest.fixture
async def client():
    async with make_client([RAGAnswer(answer="D+30.", cited_chunk_ids=["c1"])]) as c:
        yield c


async def test_ask_returns_answer_with_citations(client):
    resp = await client.post("/ask", json={"question": "Qual o prazo de resgate?"})
    assert resp.status_code == 200
    assert resp.json() == {
        "answer": "D+30.",
        "citations": [
            {"doc": "fundo_regulamento.pdf", "page": 3, "snippet": "O prazo de resgate é D+30."}
        ],
        "refused": False,
        "trace_id": None,
    }
    assert resp.headers["X-Request-ID"]


async def test_ask_refusal():
    async with make_client([], chunks=[]) as c:
        body = (await c.post("/ask", json={"question": "Qual a cotação do bitcoin?"})).json()
    assert body["refused"] is True and body["citations"] == []


async def test_ask_validation_error_is_uniform(client):
    resp = await client.post("/ask", json={"question": "", "extra": 1})
    assert resp.status_code == 422
    err = resp.json()["error"]
    assert err["code"] == "validation_error"
    assert "question" in err["message"] and "extra" in err["message"]
    assert err["request_id"] == resp.headers["X-Request-ID"]


async def test_request_id_is_propagated(client):
    resp = await client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert resp.headers["X-Request-ID"] == "abc-123"
    bad = await client.get("/health", headers={"X-Request-ID": "bad id; with spaces"})
    assert bad.headers["X-Request-ID"] != "bad id; with spaces"


async def test_health_ok_and_degraded(client):
    assert (await client.get("/health")).json() == {"status": "ok", "database": "ok"}
    async with make_client(db_fail=True) as c:
        resp = await c.get("/health")
    assert resp.status_code == 503 and resp.json()["status"] == "degraded"


async def test_funds(client):
    assert (await client.get("/funds")).json() == [{"fund_id": "fundo", "fund_name": "Fundo X"}]


async def test_unknown_route_uses_error_body(client):
    resp = await client.get("/nao-existe")
    assert resp.status_code == 404 and resp.json()["error"]["code"] == "not_found"


async def test_unhandled_error_is_500_without_details():
    async with make_client([]) as c:  # empty LLM queue -> RuntimeError inside the answerer
        resp = await c.post("/ask", json={"question": "q"})
    assert resp.status_code == 500
    assert resp.json()["error"] == {
        "code": "internal_error",
        "message": "internal server error",
        "request_id": resp.headers["X-Request-ID"],
    }


INGEST_FIELDS = {
    "doc_id": "fundo_lamina",
    "fund_id": "fundo",
    "fund_name": "Fundo X",
    "doc_type": "lamina",
    "source_url": "https://example.com/l.pdf",
}


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "errada"}])
async def test_ingest_requires_api_key(client, headers):
    resp = await client.post("/ingest", json=INGEST_FIELDS, headers=headers)
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"


@pytest.fixture
def captured_ingest(monkeypatch):
    calls = []

    async def fake_ingest(path, meta, *, session_factory, embedder):
        calls.append((path.read_bytes(), meta))
        return IngestResult(meta.doc_id, IngestStatus.created, pages=1, chunks=2, tokens=30)

    monkeypatch.setattr(routes, "run_ingest", fake_ingest)
    return calls


async def test_ingest_upload(client, captured_ingest):
    resp = await client.post(
        "/ingest",
        data=INGEST_FIELDS,
        files={"file": ("x.pdf", b"%PDF-1.7 conteudo", "application/pdf")},
        headers={"X-API-Key": ADMIN_KEY},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "doc_id": "fundo_lamina",
        "status": "created",
        "pages": 1,
        "chunks": 2,
        "tokens": 30,
    }
    content, meta = captured_ingest[0]
    assert content == b"%PDF-1.7 conteudo"
    assert meta.filename == "fundo_lamina.pdf" and meta.fund_id == "fundo"


async def test_ingest_upload_rejects_non_pdf(client, captured_ingest):
    resp = await client.post(
        "/ingest",
        data=INGEST_FIELDS,
        files={"file": ("x.pdf", b"<html>", "application/pdf")},
        headers={"X-API-Key": ADMIN_KEY},
    )
    assert resp.status_code == 422 and captured_ingest == []


async def test_ingest_json_downloads_source_url(client, captured_ingest, monkeypatch):
    async def fake_fetch(url, dest, **_):
        dest.write_bytes(b"%PDF baixado")
        return 12

    monkeypatch.setattr(routes, "fetch_pdf", fake_fetch)
    resp = await client.post("/ingest", json=INGEST_FIELDS, headers={"X-API-Key": ADMIN_KEY})
    assert resp.status_code == 200
    assert captured_ingest[0][0] == b"%PDF baixado"


async def test_ingest_bad_metadata_and_media_type(client, captured_ingest):
    h = {"X-API-Key": ADMIN_KEY}
    bad = await client.post("/ingest", json=INGEST_FIELDS | {"doc_type": "xyz"}, headers=h)
    assert bad.status_code == 422 and "doc_type" in bad.json()["error"]["message"]
    text = await client.post("/ingest", content=b"x", headers=h | {"content-type": "text/plain"})
    assert text.status_code == 415
