"""Provider factories, embeddings fitting, tools/JSON fallbacks, Retry-After. No network."""

import json
import math

import httpx2
import pytest
from openai import AsyncOpenAI
from pydantic import BaseModel, SecretStr

from app.agent.fallback import ToolFallbackAnswerer
from app.core.config import Settings
from app.core.interfaces import Message, ToolSpec
from app.core.llm_openai import (
    OpenAIEmbeddingClient,
    OpenAILLMClient,
    ToolsNotSupportedError,
    fit_embedding,
)
from app.core.providers import (
    LocalEmbeddingClient,
    ProviderConfigError,
    build_embedding_client,
    build_llm_client,
    embedding_model_name,
    llm_model_name,
)
from app.core.schemas import AskResponse
from app.core.tracing import estimate_cost


def cfg(**kw) -> Settings:
    return Settings(_env_file=None, embedding_dim=4, **kw)


def sdk(*responses: httpx2.Response, base_url="https://x.test/v1/", headers=None):
    queue = list(responses)
    seen: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return queue.pop(0)

    client = AsyncOpenAI(
        api_key="k",
        base_url=base_url,
        default_headers=headers,
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handle)),
    )
    return client, seen


def completion(content: str | None = "ok", model="m") -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "id": "c",
            "object": "chat.completion",
            "created": 1,
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": content},
                }
            ],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        },
    )


def error(status: int, msg: str, headers=None) -> httpx2.Response:
    return httpx2.Response(status, json={"error": {"message": msg}}, headers=headers)


# ----------------------------------------------------------------------- factory / config


def test_factory_openai_default():
    llm = build_llm_client(cfg(openai_api_key=SecretStr("sk")))
    assert isinstance(llm, OpenAILLMClient) and llm.provider == "openai"
    assert llm._model == "gpt-4o-mini"


def test_factory_openrouter_url_headers_model():
    s = cfg(
        llm_provider="openrouter",
        openrouter_api_key=SecretStr("or-key"),
        openrouter_http_referer="https://app.test",
    )
    llm = build_llm_client(s)
    assert llm.provider == "openrouter"
    assert llm._model == llm_model_name(s) == "nvidia/nemotron-3.5-super-vl:free"
    assert str(llm._client.base_url) == "https://openrouter.ai/api/v1/"
    assert llm._client.api_key == "or-key"
    headers = llm._client.default_headers
    assert headers["HTTP-Referer"] == "https://app.test"
    assert headers["X-Title"] == "InvestDocs AI"


def test_factory_gemini_url_and_model():
    s = cfg(llm_provider="gemini", gemini_api_key=SecretStr("g-key"))
    llm = build_llm_client(s)
    assert llm.provider == "gemini"
    assert str(llm._client.base_url) == "https://generativelanguage.googleapis.com/v1beta/openai/"
    assert llm._client.api_key == "g-key"
    assert llm._model == "gemini-3.5-flash-lite"


@pytest.mark.parametrize(
    ("kw", "key"),
    [
        ({"llm_provider": "openrouter"}, "OPENROUTER_API_KEY"),
        ({"llm_provider": "gemini"}, "GEMINI_API_KEY"),
        ({"embedding_provider": "gemini"}, "GEMINI_API_KEY"),
    ],
)
def test_missing_key_gives_clear_error(kw, key):
    s = cfg(**kw)
    with pytest.raises(ProviderConfigError, match=key):
        if "llm_provider" in kw:
            build_llm_client(s)
        else:
            build_embedding_client(s)


def test_container_validates_at_startup():
    from app.api.deps import Container

    with pytest.raises(ProviderConfigError, match="GEMINI_API_KEY"):
        Container(
            settings=cfg(embedding_provider="gemini"),
            engine=None,  # type: ignore[arg-type]
            session_factory=None,  # type: ignore[arg-type]
        )


def test_embedding_factory_selects_client():
    assert isinstance(
        build_embedding_client(cfg(openai_api_key=SecretStr("sk"))), OpenAIEmbeddingClient
    )
    g = build_embedding_client(cfg(embedding_provider="gemini", gemini_api_key=SecretStr("g")))
    assert isinstance(g, OpenAIEmbeddingClient) and g.model == "gemini-embedding-001"
    assert g._client.base_url.host == "generativelanguage.googleapis.com"
    loc = cfg(embedding_provider="local")
    assert isinstance(build_embedding_client(loc), LocalEmbeddingClient)
    assert embedding_model_name(loc).endswith("MiniLM-L12-v2")


def test_independent_providers_openrouter_chat_gemini_embeddings():
    s = cfg(
        llm_provider="openrouter",
        openrouter_api_key=SecretStr("o"),
        embedding_provider="gemini",
        gemini_api_key=SecretStr("g"),
    )
    assert build_llm_client(s).provider == "openrouter"
    assert build_embedding_client(s).model == "gemini-embedding-001"


# ----------------------------------------------------------------------- embeddings


def test_fit_embedding_pad_preserves_cosine():
    a, b = [1.0, 2.0, 3.0], [3.0, -1.0, 2.0]

    def cos(x, y):
        return sum(i * j for i, j in zip(x, y, strict=True)) / (math.hypot(*x) * math.hypot(*y))

    pa, pb = fit_embedding(a, 6, normalize=False), fit_embedding(b, 6, normalize=False)
    assert pa == [1.0, 2.0, 3.0, 0.0, 0.0, 0.0]
    assert cos(pa, pb) == pytest.approx(cos(a, b))


def test_fit_embedding_truncates_and_normalizes():
    out = fit_embedding([3.0, 4.0, 100.0], 2, normalize=False)
    assert out == pytest.approx([0.6, 0.8])


async def test_gemini_embeddings_send_dimensions_and_normalize():
    s = cfg(embedding_provider="gemini", gemini_api_key=SecretStr("g"))
    resp = httpx2.Response(
        200,
        json={
            "object": "list",
            "model": "gemini-embedding-001",
            "data": [{"object": "embedding", "index": 0, "embedding": [3.0, 4.0, 0.0, 0.0]}],
            "usage": {"prompt_tokens": 1, "total_tokens": 1},
        },
    )
    client, seen = sdk(resp)
    emb = build_embedding_client(s, client=client)
    (vec,) = await emb.embed(["x"])
    body = json.loads(seen[0].content)
    assert body["model"] == "gemini-embedding-001" and body["dimensions"] == 4
    assert vec == pytest.approx([0.6, 0.8, 0.0, 0.0])


async def test_local_embeddings_pad_and_normalize():
    class FakeFast:
        def embed(self, texts):
            return ([3.0, 4.0] for _ in texts)

    emb = LocalEmbeddingClient(cfg(embedding_provider="local"), model=FakeFast())
    vecs = await emb.embed(["a", "b"])
    assert len(vecs) == 2 and len(vecs[0]) == emb.dim == 4
    assert vecs[0] == pytest.approx([0.6, 0.8, 0.0, 0.0])
    assert await emb.embed([]) == []


# ----------------------------------------------------------------------- tools / json fallback


TOOL = ToolSpec(name="t", description="d")


async def test_tools_rejected_raises_specific_error():
    client, _ = sdk(error(404, "No endpoints found that support tool use."))
    llm = OpenAILLMClient(cfg(), client=client, provider="openrouter", wait_multiplier=0)
    with pytest.raises(ToolsNotSupportedError):
        await llm.complete([Message(role="user", content="q")], tools=[TOOL])


async def test_unrelated_400_is_not_tools_error():
    import openai

    client, _ = sdk(error(400, "context length exceeded"))
    llm = OpenAILLMClient(cfg(), client=client, wait_multiplier=0)
    with pytest.raises(openai.BadRequestError):
        await llm.complete([Message(role="user", content="q")], tools=[TOOL])


class Out(BaseModel):
    text: str


async def test_json_prompt_fallback_with_one_retry():
    client, seen = sdk(
        error(400, "response_format json_schema is not supported"),
        completion("not json"),
        completion('```json\n{"text": "ok"}\n```'),
    )
    llm = OpenAILLMClient(cfg(), client=client, wait_multiplier=0)
    res = await llm.complete([Message(role="user", content="q")], response_model=Out)
    assert res.parsed == Out(text="ok")
    assert len(seen) == 3
    assert "response_format" not in json.loads(seen[1].content)
    assert "JSON Schema" in json.loads(seen[1].content)["messages"][-1]["content"]


async def test_json_prompt_fallback_fails_after_one_retry():
    from pydantic import ValidationError

    client, _ = sdk(error(400, "json_schema unsupported"), completion("x"), completion("y"))
    llm = OpenAILLMClient(cfg(), client=client, wait_multiplier=0)
    with pytest.raises(ValidationError):
        await llm.complete([Message(role="user", content="q")], response_model=Out)


async def test_rate_limit_honors_retry_after(monkeypatch):
    import asyncio

    sleeps: list[float] = []

    async def fake_sleep(d):
        sleeps.append(d)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    client, _ = sdk(error(429, "slow down", {"Retry-After": "7"}), completion("ok"))
    llm = OpenAILLMClient(cfg(), client=client, wait_multiplier=0)
    res = await llm.complete([Message(role="user", content="q")])
    assert res.content == "ok"
    assert sleeps == [7.0]


class _Raises:
    async def answer(self, question, fund_ids=None):
        raise ToolsNotSupportedError("no tools")


class _Ok:
    calls = 0

    async def answer(self, question, fund_ids=None):
        _Ok.calls += 1
        return AskResponse(answer="simple", citations=[], refused=False)


async def test_agent_falls_back_to_simple_and_sticks():
    a = ToolFallbackAnswerer(_Raises(), _Ok())
    assert (await a.answer("q")).answer == "simple"
    assert (await a.answer("q")).answer == "simple"
    assert _Ok.calls == 2


# ----------------------------------------------------------------------- cost


@pytest.mark.parametrize(
    "model", ["openai/gpt-oss-120b:free", "gemini-2.5-flash-lite", "models/gemini-2.5-flash"]
)
def test_free_models_cost_zero(model):
    assert estimate_cost(model, 1000, 1000) == {"input": 0.0, "output": 0.0, "total": 0.0}


def test_price_override_and_unknown():
    cost = estimate_cost("gemini-2.5-flash", 1_000_000, 0, {"gemini-2.5-flash": (0.3, 2.5)})
    assert cost is not None and cost["total"] == pytest.approx(0.3)
    assert estimate_cost("unknown/model", 1, 1) is None
