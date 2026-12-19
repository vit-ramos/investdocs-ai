"""Exercise the HTTP contract and the actual SDK client against in-process transports."""

import json
import logging
from contextlib import asynccontextmanager, contextmanager
from types import SimpleNamespace

import httpx
import pytest
from openai import AsyncOpenAI
from sqlalchemy.exc import ProgrammingError

from app.agent.simple_rag import RAGAnswer
from app.api import deps
from app.api.deps import Container
from app.api.main import create_app
from app.core import providers
from app.core.config import Settings
from app.core.fakes import FakeLLMClient
from app.core.logging import configure_logging, get_logger
from app.core.tracing import Tracer, span
from tests.api.test_routes import FakeRetriever, chunk
from tests.conftest import FakeDemoQuota

GEMINI_SERVER_KEY = "AIzaServerEmbeddingTestCredential"
VISITOR_KEY = "AIzaFirstVisitorKeyForTesting"
OTHER_KEY = "AIzaSecondVisitorKeyForTesting"


def headers(key=VISITOR_KEY, provider="gemini"):
    return {"X-LLM-Provider": provider, "X-LLM-Api-Key": key}


class CapturingBackend:
    def __init__(self) -> None:
        self.events = []
        self.exceptions = []

    @contextmanager
    def observe(self, name, kind, input, metadata):
        self.events.append({"name": name, "kind": kind, "input": input, "metadata": metadata})
        try:
            yield self
        except BaseException as exc:
            # Simulates a backend that would record raw exception details if given the chance.
            self.exceptions.append(exc)
            raise

    def update(self, **fields):
        self.events.append(fields)

    trace_id = "trace-byok-test"


def completion(answer, model):
    return httpx.Response(
        200,
        json={
            "id": "test",
            "model": model,
            "object": "chat.completion",
            "created": 0,
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": json.dumps({"answer": answer, "cited_chunk_ids": ["c1"]}),
                    },
                }
            ],
        },
    )


@pytest.fixture
def byok_app(monkeypatch):
    calls = []
    clients = []
    backend = CapturingBackend()
    demo_llm = FakeLLMClient([RAGAnswer(answer="Resposta demo", cited_chunk_ids=["c1"])] * 5)

    class RetrievingWithEmbeddings(FakeRetriever):
        def __init__(self, embedder):
            super().__init__([chunk("c1")])
            self.embedder = embedder

        async def search(self, query, k, fund_ids=None):
            await self.embedder.embed([query])
            return await super().search(query, k, fund_ids)

    def make_sdk(key, base_url, _headers=None):
        async def dispatch(request):
            data = json.loads(request.content)
            calls.append((key, request.headers["Authorization"], request.url.path, data))
            if request.url.path.endswith("/embeddings"):
                return httpx.Response(
                    200,
                    json={
                        "data": [{"index": 0, "embedding": [1.0], "object": "embedding"}],
                        "model": data["model"],
                        "object": "list",
                        "usage": {"prompt_tokens": 1, "total_tokens": 1},
                    },
                )
            return answer(request, data, key)

        sdk = AsyncOpenAI(
            api_key=key,
            base_url=base_url,
            max_retries=0,
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(dispatch)),
        )
        clients.append((key, sdk))
        return sdk

    def answer(_request, data, key):
        return answer.handler(data, key)

    answer.handler = lambda data, _key: completion("Resposta BYOK", data["model"])
    monkeypatch.setattr(providers, "make_client", make_sdk)
    monkeypatch.setattr(
        deps, "build_retriever", lambda _, *, embedder, **__: RetrievingWithEmbeddings(embedder)
    )

    @contextmanager
    def build(**overrides):
        settings = Settings(
            _env_file=None,
            **(
                {
                    "openai_api_key": "demo-server-key",
                    "embedding_provider": "gemini",
                    "gemini_api_key": GEMINI_SERVER_KEY,
                    "agent_mode": "simple",
                    "trust_railway_proxy": True,
                }
                | overrides
            ),
        )
        container = Container(
            settings, engine=None, session_factory=None, _llm=demo_llm, _tracer=Tracer(backend)
        )
        app = create_app(container=container)
        app.state.demo_quota = FakeDemoQuota()
        transport = httpx.ASGITransport(app=app)
        yield httpx.AsyncClient(transport=transport, base_url="http://test")

    return build, calls, clients, backend, demo_llm, answer


async def test_ask_selects_mode_and_closes_each_byok_client(byok_app):
    build, calls, clients, backend, demo_llm, _ = byok_app
    with build() as client:
        async with client:
            public = await client.get("/config/public")
            allowed = public.json()["byok_models"]["gemini"]
            demo = await client.post("/ask", json={"question": "q"})
            first = await client.post("/ask", json={"question": "q"}, headers=headers())
            second = await client.post(
                "/ask",
                json={"question": "q"},
                headers=(headers(OTHER_KEY) | {"X-LLM-Model": allowed[1]}),
            )
    assert [item.json()["answer"] for item in (demo, first, second)] == [
        "Resposta demo",
        "Resposta BYOK",
        "Resposta BYOK",
    ]
    assert len(demo_llm.calls) == 1
    embedding_calls = [call for call in calls if call[2].endswith("/embeddings")]
    chat_calls = [call for call in calls if call[2].endswith("/chat/completions")]
    assert [(key, auth, data["model"]) for key, auth, _, data in embedding_calls] == [
        (GEMINI_SERVER_KEY, f"Bearer {GEMINI_SERVER_KEY}", "gemini-embedding-001")
    ] * 3
    assert [(key, auth, data["model"]) for key, auth, _, data in chat_calls] == [
        (VISITOR_KEY, f"Bearer {VISITOR_KEY}", allowed[0]),
        (OTHER_KEY, f"Bearer {OTHER_KEY}", allowed[1]),
    ]
    assert [key for key, _ in clients] == [GEMINI_SERVER_KEY, VISITOR_KEY, OTHER_KEY]
    assert all(client.is_closed for key, client in clients if key != GEMINI_SERVER_KEY)
    assert [
        (event["metadata"]["mode"], event["metadata"]["provider"], event["metadata"]["model"])
        for event in backend.events
        if event.get("name") == "ask"
    ] == [
        ("demo", "openai", "gpt-4o-mini"),
        ("byok", "gemini", allowed[0]),
        ("byok", "gemini", allowed[1]),
    ]


@pytest.mark.parametrize(
    "bad_headers",
    [
        {"X-LLM-Api-Key": VISITOR_KEY},
        {"X-LLM-Provider": "gemini"},
        {"X-LLM-Model": "gemini-3.5-flash-lite"},
        headers(provider="unknown"),
        headers(key="X"),
        headers(key="AIza" + "A" * 513),
        headers() | {"X-LLM-Model": ""},
        headers() | {"X-LLM-Model": "unauthorized-model"},
        [*headers().items(), ("X-LLM-Api-Key", OTHER_KEY)],
    ],
)
async def test_invalid_byok_never_falls_back_to_demo(byok_app, bad_headers):
    build, calls, _, backend, demo_llm, _ = byok_app
    with build() as client:
        async with client:
            result = await client.post("/ask", json={"question": "q"}, headers=bad_headers)
            config = await client.get("/config/public")
    assert result.status_code == 400 and result.json()["error"]["code"] == "bad_request"
    assert VISITOR_KEY not in result.text and OTHER_KEY not in result.text
    assert config.json()["demo_remaining_today"] == 200
    assert not calls and not backend.events and not demo_llm.calls


async def test_demo_and_byok_limits_are_independent_and_public_config_updates(byok_app):
    build, _, _, _, _, _ = byok_app
    with build(
        demo_daily_limit=2,
        ask_rate_limit="1/minute",
        byok_rate_limit="2/minute",
        byok_allowed_models={"gemini": ["allowed"]},
    ) as client:
        async with client:

            async def ask(ip, extra=None):
                return await client.post(
                    "/ask", json={"question": "q"}, headers=({"X-Real-IP": ip} | (extra or {}))
                )

            assert (await ask("8.8.8.8")).status_code == 200
            assert (await ask("8.8.8.8")).json()["error"]["code"] == "rate_limited"
            assert (await ask("9.9.9.9")).status_code == 200
            assert (await ask("1.1.1.1")).json()["error"]["code"] == "demo_exhausted"
            assert (await ask("8.8.8.8", headers())).status_code == 200
            assert (await ask("8.8.8.8", headers())).status_code == 200
            limited = await ask("8.8.8.8", headers())
            assert limited.json()["error"]["code"] == "byok_ip_rate_limited"
            assert int(limited.headers["Retry-After"]) > 0
            disabled_provider = await ask("1.1.1.1", headers("sk-" + "A" * 30, "openai"))
            assert disabled_provider.status_code == 400
            config = (await client.get("/config/public")).json()
    assert config == {
        "demo_enabled": True,
        "demo_remaining_today": 0,
        "byok_models": {"gemini": ["allowed"]},
    }


@pytest.mark.parametrize(
    "failure",
    [ProgrammingError(None, None, Exception("quota table missing")), OSError("db unavailable")],
)
async def test_demo_quota_unavailable_returns_503(failure):
    @asynccontextmanager
    async def session():
        async def scalar(*_args):
            raise failure

        yield SimpleNamespace(scalar=scalar)

    class UnavailableQuotaSessions:
        __call__ = begin = staticmethod(session)

    container = Container(
        settings=Settings(openai_api_key="demo", _env_file=None),
        engine=None,
        session_factory=UnavailableQuotaSessions(),
    )
    transport = httpx.ASGITransport(app=create_app(container=container, enforce_demo_quota=True))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        config = await client.get("/config/public")
        assert config.json()["demo_remaining_today"] is None
        answer = await client.post("/ask", json={"question": "q"})
    assert answer.status_code == 503
    assert answer.json()["error"]["code"] == "demo_unavailable"


@pytest.mark.parametrize("overrides", [{"demo_daily_limit": 0}, {"llm_provider": "openrouter"}])
async def test_disabled_demo_still_accepts_byok(byok_app, overrides):
    build, _, _, _, _, _ = byok_app
    with build(**overrides) as client:
        async with client:
            assert (await client.get("/config/public")).json()["demo_enabled"] is False
            demo = await client.post("/ask", json={"question": "q"})
            assert demo.json()["error"]["code"] == "demo_disabled"
            assert (await client.post("/ask", json={"question": "q"}, headers=headers())).is_success


@pytest.mark.parametrize(
    ("status", "provider_code", "expected", "api_code"),
    [
        (400, "API_KEY_INVALID", 401, "byok_invalid_key"),
        (401, "bad_key", 401, "byok_invalid_key"),
        (402, "payment_required", 402, "byok_quota"),
        (429, "insufficient_quota", 402, "byok_quota"),
        (429, "rate_limit", 429, "byok_rate_limited"),
        (500, "bad_upstream", 502, "byok_provider_error"),
    ],
)
async def test_sensitive_provider_errors_never_leave_request(
    byok_app, capsys, status, provider_code, expected, api_code
):
    build, _, clients, backend, demo_llm, answer = byok_app
    configure_logging("DEBUG")

    def provider_failure(_data, key):
        message = f"upstream error for {key}"
        with span("fake-upstream", input={"X-LLM-Api-Key": "raw-header-value"}) as trace:
            trace.update(
                metadata={"echo": key, "headers": [(b"X-LLM-Api-Key", b"raw-header-value")]}
            )
        try:
            raise RuntimeError(message)
        except RuntimeError:
            get_logger("fake-provider").exception(
                "failure", headers={"X-LLM-API-Key": "raw-header-value"}, message=message
            )
            logging.getLogger("openai.fake").exception("failure: %s", key)
        return httpx.Response(
            status,
            json={"error": {"message": message, "code": provider_code}},
            headers={"Retry-After": "9"},
        )

    answer.handler = provider_failure
    with build() as client:
        async with client:
            response = await client.post(
                "/ask", json={"question": "q"}, headers=headers() | {"X-Request-ID": VISITOR_KEY}
            )
    logs = capsys.readouterr().out
    assert response.status_code == expected
    assert response.json()["error"]["code"] == api_code
    assert response.headers.get("Retry-After") == ("9" if expected == 429 else None)
    assert "fake-upstream" in repr(backend.events)
    assert "upstream error for [redacted]" in logs and "failure: [redacted]" in logs
    assert not backend.exceptions and not demo_llm.calls
    for secret in (VISITOR_KEY, "raw-header-value"):
        assert secret not in str(response.headers) + response.text + logs + repr(backend.events)
    assert clients[-1][1].is_closed


async def test_key_echo_is_redacted_in_inputs_outputs_and_traces(byok_app):
    build, calls, _, backend, _, answer = byok_app
    answer.handler = lambda data, key: completion(f"resposta inclui {key}", data["model"])
    with build() as client:
        async with client:
            response = await client.post(
                "/ask", json={"question": f"prazo {VISITOR_KEY}"}, headers=headers()
            )
    assert response.json()["answer"] == "resposta inclui [redacted]"
    assert VISITOR_KEY not in repr(backend.events)
    assert all(VISITOR_KEY not in repr(payload) for *_, payload in calls)
