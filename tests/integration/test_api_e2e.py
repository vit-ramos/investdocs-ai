"""End-to-end through the API on a real database: upload a PDF, list funds, ask."""

import asyncio

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.agent.simple_rag import RAGAnswer, SimpleRAG
from app.api.byok import AskError
from app.api.deps import Container
from app.api.main import create_app
from app.api.rate_limit import DemoDailyQuota
from app.core.config import Settings
from app.core.db import create_session_factory
from app.core.fakes import FakeEmbeddingClient, FakeLLMClient
from app.retrieval.bm25 import BM25Retriever
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.vector import VectorRetriever
from tests.ingestion.pdf_factory import make_pdf

pytestmark = pytest.mark.integration


async def test_demo_quota_is_shared_atomically_and_ignores_yesterday(db_engine: AsyncEngine):
    factory = create_session_factory(db_engine)
    policies = [DemoDailyQuota(), DemoDailyQuota()]
    async with db_engine.begin() as conn:
        await conn.execute(text("DROP TABLE IF EXISTS investdocs_demo_usage"))

    async def reserve(index):
        await policies[index % len(policies)].consume(factory, 3)

    try:
        outcomes = await asyncio.gather(*(reserve(i) for i in range(8)), return_exceptions=True)
        assert outcomes.count(None) == 3
        assert all(
            outcome is None or isinstance(outcome, AskError) and outcome.code == "demo_exhausted"
            for outcome in outcomes
        )
        assert await DemoDailyQuota().remaining(factory, 3) == 0
        async with db_engine.begin() as conn:
            await conn.execute(text("UPDATE investdocs_demo_usage SET day = day - 1"))
        assert await DemoDailyQuota().remaining(factory, 3) == 3
        await reserve(0)
        assert await policies[1].remaining(factory, 3) == 2
    finally:
        async with db_engine.begin() as conn:
            await conn.execute(text("TRUNCATE TABLE investdocs_demo_usage"))


class CitingLLM(FakeLLMClient):
    """Answers by citing the first chunk id that appears in the prompt."""

    async def complete(self, messages, *, response_model=None, tools=None):
        self.calls.append({"messages": messages})
        prompt = messages[-1].content
        first_id = prompt.split("id: ", 1)[1].split(" |", 1)[0]
        return await FakeLLMClient(
            [RAGAnswer(answer="O resgate é em D+30.", cited_chunk_ids=[first_id])]
        ).complete(messages, response_model=response_model)


async def test_upload_then_ask(db_engine: AsyncEngine, tmp_path):
    async with db_engine.begin() as conn:
        await conn.execute(text("TRUNCATE TABLE chunks, documents CASCADE"))
    factory = create_session_factory(db_engine)
    embedder = FakeEmbeddingClient()
    retriever = HybridRetriever([VectorRetriever(factory, embedder), BM25Retriever(factory)])
    container = Container(
        settings=Settings(admin_api_key="k", openai_api_key="demo"),
        engine=db_engine,
        session_factory=factory,
        _embedder=embedder,
        _answerer=SimpleRAG(retriever, CitingLLM([]), k=4),
    )
    pdf = make_pdf(
        tmp_path / "r.pdf",
        [["Política de investimento em títulos públicos."], ["O prazo de resgate é D+30."]],
    )
    transport = httpx.ASGITransport(app=create_app(container=container, enforce_demo_quota=True))
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        assert (await client.get("/health")).json()["database"] == "ok"

        resp = await client.post(
            "/ingest",
            data={
                "doc_id": "fundo-y_regulamento",
                "fund_id": "fundo-y",
                "fund_name": "Fundo Y",
                "doc_type": "regulamento",
                "source_url": "https://example.com/y.pdf",
            },
            files={"file": ("r.pdf", pdf.read_bytes(), "application/pdf")},
            headers={"X-API-Key": "k"},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["chunks"] == 2

        again = await client.post(
            "/ingest",
            data={
                "doc_id": "fundo-y_regulamento",
                "fund_id": "fundo-y",
                "fund_name": "Fundo Y",
                "doc_type": "regulamento",
                "source_url": "https://example.com/y.pdf",
            },
            files={"file": ("r.pdf", pdf.read_bytes(), "application/pdf")},
            headers={"X-API-Key": "k"},
        )
        assert again.json()["status"] == "skipped"

        funds = (await client.get("/funds")).json()
        assert funds == [{"fund_id": "fundo-y", "fund_name": "Fundo Y"}]

        answer = (
            await client.post(
                "/ask", json={"question": "prazo de resgate", "fund_ids": ["fundo-y"]}
            )
        ).json()
        assert answer["refused"] is False
        assert answer["citations"][0]["doc"] == "fundo-y_regulamento.pdf"
        assert answer["citations"][0]["page"] in (1, 2)
