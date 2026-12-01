"""OpenAI clients tested against a mocked HTTP transport; no network.

The openai SDK (v3) is built on ``httpx2``, so we inject an ``httpx2.MockTransport``.
"""

import json

import httpx2
import openai
import pytest
from openai import AsyncOpenAI
from pydantic import BaseModel, SecretStr

from app.core.config import Settings
from app.core.interfaces import EmbeddingClient, LLMClient, Message, ToolSpec
from app.core.llm_openai import OpenAIEmbeddingClient, OpenAILLMClient


class Answer(BaseModel):
    text: str


class MockOpenAI:
    """Serves queued HTTP responses and records the requests it receives."""

    def __init__(self, *responses: httpx2.Response) -> None:
        self._queue = list(responses)
        self.requests: list[httpx2.Request] = []
        transport = httpx2.MockTransport(self._handle)
        self.sdk = AsyncOpenAI(
            api_key="sk-test",
            base_url="https://openai.test/v1",
            max_retries=0,
            http_client=httpx2.AsyncClient(transport=transport),
        )

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if not self._queue:
            raise AssertionError("Unexpected extra HTTP request")
        return self._queue.pop(0)

    def body(self, i: int = 0) -> dict:
        return json.loads(self.requests[i].content)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        openai_api_key=SecretStr("sk-test"),
        openai_model="gpt-test",
        embedding_dim=4,
    )


def _completion(message: dict) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "id": "chatcmpl-1",
            "object": "chat.completion",
            "created": 1,
            "model": "gpt-test",
            "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18},
        },
    )


def _error(status: int) -> httpx2.Response:
    return httpx2.Response(status, json={"error": {"message": f"error {status}"}})


def _llm(settings: Settings, mock: MockOpenAI) -> OpenAILLMClient:
    return OpenAILLMClient(settings, client=mock.sdk, wait_multiplier=0)


async def test_simple_completion(settings):
    mock = MockOpenAI(_completion({"role": "assistant", "content": "olá"}))
    llm = _llm(settings, mock)
    assert isinstance(llm, LLMClient)
    result = await llm.complete([Message(role="user", content="oi")])
    assert result.content == "olá"
    assert result.parsed is None and result.tool_calls == []
    assert (result.usage.input_tokens, result.usage.output_tokens) == (11, 7)
    assert result.model == "gpt-test"
    assert mock.body()["model"] == "gpt-test"
    assert mock.body()["messages"] == [{"role": "user", "content": "oi"}]


async def test_structured_output(settings):
    mock = MockOpenAI(_completion({"role": "assistant", "content": '{"text": "ok"}'}))
    result = await _llm(settings, mock).complete(
        [Message(role="user", content="q")], response_model=Answer
    )
    assert result.parsed == Answer(text="ok")
    assert mock.body()["response_format"]["type"] == "json_schema"


async def test_tool_calls(settings):
    mock = MockOpenAI(
        _completion(
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "search", "arguments": '{"query": "taxa"}'},
                    }
                ],
            }
        )
    )
    tool = ToolSpec(
        name="search",
        description="Search docs",
        parameters={"type": "object", "properties": {"query": {"type": "string"}}},
    )
    result = await _llm(settings, mock).complete([Message(role="user", content="q")], tools=[tool])
    assert result.content is None
    assert [(c.id, c.name, c.arguments) for c in result.tool_calls] == [
        ("call_1", "search", {"query": "taxa"})
    ]
    assert mock.body()["tools"][0]["type"] == "function"
    assert mock.body()["tools"][0]["function"]["name"] == "search"


async def test_retries_on_429_and_5xx_then_succeeds(settings):
    mock = MockOpenAI(
        _error(429), _error(500), _completion({"role": "assistant", "content": "done"})
    )
    result = await _llm(settings, mock).complete([Message(role="user", content="q")])
    assert result.content == "done"
    assert len(mock.requests) == 3


async def test_gives_up_after_three_attempts(settings):
    mock = MockOpenAI(_error(500), _error(500), _error(500))
    with pytest.raises(openai.InternalServerError):
        await _llm(settings, mock).complete([Message(role="user", content="q")])
    assert len(mock.requests) == 3


async def test_no_retry_on_client_error(settings):
    mock = MockOpenAI(_error(400))
    with pytest.raises(openai.BadRequestError):
        await _llm(settings, mock).complete([Message(role="user", content="q")])
    assert len(mock.requests) == 1


def _embeddings(n: int, start: int = 0) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "object": "list",
            "model": "text-embedding-3-small",
            "data": [
                {"object": "embedding", "index": i, "embedding": [float(start + i)] * 4}
                for i in range(n)
            ],
            "usage": {"prompt_tokens": 1, "total_tokens": 1},
        },
    )


async def test_embeddings_batching(settings):
    mock = MockOpenAI(_embeddings(2), _embeddings(1, start=10))
    client = OpenAIEmbeddingClient(settings, batch_size=2, client=mock.sdk, wait_multiplier=0)
    assert isinstance(client, EmbeddingClient)
    assert client.dim == 4
    vectors = await client.embed(["a", "b", "c"])
    assert vectors == [[0.0] * 4, [1.0] * 4, [10.0] * 4]
    assert [mock.body(i)["input"] for i in range(2)] == [["a", "b"], ["c"]]


async def test_embeddings_retry(settings):
    mock = MockOpenAI(_error(429), _embeddings(1))
    client = OpenAIEmbeddingClient(settings, client=mock.sdk, wait_multiplier=0)
    assert await client.embed(["a"]) == [[0.0] * 4]
    assert len(mock.requests) == 2


def test_parse_tool_arguments_tolerates_bad_json():
    from app.core.llm_openai import _parse_arguments

    assert _parse_arguments("calc", '{"a": 1}') == {"a": 1}
    assert _parse_arguments("calc", None) == {}
    assert _parse_arguments("calc", '{"a": ') == {}
    assert _parse_arguments("calc", "[1, 2]") == {}
