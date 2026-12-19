import json
from contextlib import contextmanager
from contextvars import ContextVar

import httpx
import pytest

from app.agent.simple_rag import RAGAnswer, SimpleRAG
from app.api.deps import Container
from app.api.main import create_app
from app.core.config import Settings
from app.core.fakes import FakeEmbeddingClient, FakeLLMClient
from app.core.interfaces import LLMResult, Message, Usage
from app.core.logging import configure_logging, get_logger
from app.core.schemas import RetrievedChunk
from app.core.tracing import (
    TracedLLMClient,
    TracedReranker,
    TracedRetriever,
    Tracer,
    build_tracer,
    estimate_cost,
    get_trace_id,
    span,
    traced_tool,
)
from tests.conftest import FakeDemoQuota


def chunk(cid: str, score: float = 0.8) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=cid,
        doc_id="doc",
        page_number=3,
        chunk_index=0,
        text="O prazo de resgate é D+30.",
        token_count=8,
        score=score,
        retriever="hybrid",
        filename="fundo.pdf",
        fund_id="fundo",
    )


class FakeRetriever:
    async def search(self, query, k, fund_ids=None):
        return [chunk("c1")][:k]


class FakeReranker:
    async def rerank(self, query, chunks, top_n):
        return chunks[:top_n]


class Node:
    def __init__(self, name, kind, input, metadata, parent):
        self.name, self.kind, self.input, self.metadata = name, kind, input, metadata
        self.parent = parent
        self.fields: dict = {}
        self.trace_id = parent.trace_id if parent else f"trace-{id(self)}"
        self.children: list[Node] = []
        self.ended = False

    def update(self, **fields):
        self.fields.update(fields)


class FakeBackend:
    """In-memory backend recording the span tree."""

    def __init__(self, fail_on_update=False, fail_on_observe=False):
        self.roots: list[Node] = []
        self.current: ContextVar[Node | None] = ContextVar("fake_current", default=None)
        self.fail_on_update = fail_on_update
        self.fail_on_observe = fail_on_observe
        self.flushed = self.shut_down = False

    @contextmanager
    def observe(self, name, kind, input, metadata):
        if self.fail_on_observe:
            raise RuntimeError("backend down")
        parent = self.current.get()
        node = Node(name, kind, input, metadata, parent)
        if self.fail_on_update:
            node.update = lambda **_: (_ for _ in ()).throw(RuntimeError("update boom"))
        (parent.children if parent else self.roots).append(node)
        token = self.current.set(node)
        try:
            yield node
        finally:
            node.ended = True
            self.current.reset(token)

    def flush(self):
        self.flushed = True

    def shutdown(self):
        self.shut_down = True


def make_answerer(llm_inner):
    return SimpleRAG(
        TracedRetriever(FakeRetriever()),
        TracedLLMClient(llm_inner),
    )


def llm_result(model="gpt-4o-mini") -> LLMResult:
    return LLMResult(
        parsed=RAGAnswer(answer="D+30.", cited_chunk_ids=["c1"]),
        usage=Usage(input_tokens=1000, output_tokens=200),
        model=model,
    )


def make_client(backend: FakeBackend | None, answerer=None) -> httpx.AsyncClient:
    container = Container(
        settings=Settings(openai_api_key="demo", _env_file=None),
        engine=None,  # type: ignore[arg-type]
        session_factory=None,  # type: ignore[arg-type]
        _embedder=FakeEmbeddingClient(),
        _answerer=answerer or make_answerer(FakeLLMClient([llm_result()])),
        _tracer=Tracer(backend),
    )
    app = create_app(container=container)
    app.state.demo_quota = FakeDemoQuota()
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


# ------------------------------------------------------------------ no-op behaviour


async def test_noop_tracer_is_transparent():
    tracer = Tracer()
    assert not tracer.enabled
    plain = FakeLLMClient([llm_result()])
    wrapped = TracedLLMClient(FakeLLMClient([llm_result()]))
    with tracer.start_trace("t") as t:
        assert t.trace_id is None
        assert get_trace_id() is None
        a = await plain.complete([Message(role="user", content="oi")], response_model=RAGAnswer)
        b = await wrapped.complete([Message(role="user", content="oi")], response_model=RAGAnswer)
    assert a == b
    assert await TracedRetriever(FakeRetriever()).search("q", 5) == [chunk("c1")]
    assert await TracedReranker(FakeReranker()).rerank("q", [chunk("c1")], 1) == [chunk("c1")]
    tracer.flush()
    tracer.shutdown()


def test_build_tracer_disabled_is_noop():
    tracer = build_tracer(Settings(langfuse_enabled=False))
    assert not tracer.enabled


async def test_ask_without_tracing_has_no_trace_id():
    async with make_client(None) as c:
        body = (await c.post("/ask", json={"question": "prazo?"})).json()
    assert body["trace_id"] is None and body["answer"] == "D+30."


async def test_span_outside_trace_is_noop():
    with span("x") as s:
        s.update(output=1)
        assert s.trace_id is None


# ------------------------------------------------------------------ enabled behaviour


def test_estimate_cost():
    cost = estimate_cost("gpt-4o-mini-2024-07-18", 1_000_000, 1_000_000)
    assert cost == pytest.approx({"input": 0.15, "output": 0.60, "total": 0.75})
    assert estimate_cost("gpt-4o", 1_000_000, 0)["input"] == pytest.approx(2.5)
    assert estimate_cost("unknown", 1, 1) is None


async def test_span_tree_usage_cost_and_trace_id_in_response():
    backend = FakeBackend()
    async with make_client(backend) as c:
        resp = await c.post("/ask", json={"question": "prazo?", "fund_ids": ["fundo"]})
    body = resp.json()
    (root,) = backend.roots
    assert body["trace_id"] == root.trace_id
    assert root.name == "ask" and root.input == {"question": "prazo?", "fund_ids": ["fundo"]}
    assert root.metadata["request_id"] == resp.headers["X-Request-ID"]
    assert root.fields["output"] == {"answer": "D+30.", "refused": False, "citations": 1}
    assert [ch.name for ch in root.children] == ["retrieval", "llm.complete"]
    retrieval, gen = root.children
    assert retrieval.kind == "retriever"
    assert retrieval.input == {"query": "prazo?", "k": 8, "fund_ids": ["fundo"]}
    assert retrieval.fields["output"]["count"] == 1
    assert gen.kind == "generation"
    assert gen.fields["model"] == "gpt-4o-mini"
    assert gen.fields["usage_details"] == {"input": 1000, "output": 200}
    assert gen.fields["cost_details"]["total"] == pytest.approx(0.00027)
    assert all(n.ended for n in (root, retrieval, gen))


async def test_rerank_and_tool_spans_nest_under_trace():
    backend = FakeBackend()
    tracer = Tracer(backend)

    @traced_tool("calc")
    async def calc(expr: str) -> float:
        return 42.0

    with tracer.start_trace("t"):
        await TracedReranker(FakeReranker()).rerank("q", [chunk("a"), chunk("b")], 1)
        assert await calc(expr="6*7") == 42.0
    (root,) = backend.roots
    rerank, tool = root.children
    assert rerank.name == "rerank" and rerank.input["candidates"] == 2
    assert tool.name == "tool:calc" and tool.kind == "tool"
    assert tool.input == {"args": [], "expr": "6*7"} and tool.fields["output"] == 42.0
    assert get_trace_id() is None


async def test_exception_marks_span_and_propagates():
    backend = FakeBackend()
    with pytest.raises(ValueError):
        with Tracer(backend).start_trace("t") as t:
            t.update(output="x")
            raise ValueError("boom")
    (root,) = backend.roots
    assert root.fields["level"] == "ERROR" and "boom" in root.fields["status_message"]
    assert root.ended


async def test_trace_id_in_logs(capsys):
    configure_logging("INFO")
    log = get_logger("tests.tracing")
    backend = FakeBackend()
    with Tracer(backend).start_trace("t"):
        log.info("inside")
    log.info("outside")
    capsys.readouterr()  # drop output captured before the next calls
    with Tracer(backend).start_trace("t") as t:
        log.info("inside2")
        tid = t.trace_id
    log.info("outside2")
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith("{")]
    assert lines[0]["event"] == "inside2" and lines[0]["trace_id"] == tid
    assert "trace_id" not in lines[1]


@pytest.mark.parametrize("kwargs", [{"fail_on_update": True}, {"fail_on_observe": True}])
async def test_backend_failure_does_not_break_ask(kwargs):
    backend = FakeBackend(**kwargs)
    async with make_client(backend) as c:
        resp = await c.post("/ask", json={"question": "prazo?"})
    assert resp.status_code == 200
    assert resp.json()["answer"] == "D+30."


async def test_flush_and_shutdown_reach_backend():
    backend = FakeBackend()
    tracer = Tracer(backend)
    tracer.flush()
    tracer.shutdown()
    assert backend.flushed and backend.shut_down
