import math

import pytest
from pydantic import BaseModel

from app.core.fakes import FakeEmbeddingClient, FakeLLMClient
from app.core.interfaces import (
    EmbeddingClient,
    LLMClient,
    LLMResult,
    Message,
    ToolCall,
    ToolSpec,
)


class Answer(BaseModel):
    text: str


async def test_embeddings_deterministic_and_normalized():
    client = FakeEmbeddingClient()
    a1, b, a2 = await client.embed(["alpha", "beta", "alpha"])
    assert a1 == a2
    assert a1 != b
    assert len(a1) == client.dim == 1536
    assert math.isclose(math.sqrt(sum(x * x for x in a1)), 1.0, rel_tol=1e-9)
    # Determinism across instances
    assert (await FakeEmbeddingClient().embed(["alpha"]))[0] == a1


async def test_embeddings_custom_dim_and_empty():
    client = FakeEmbeddingClient(dim=8)
    assert len((await client.embed(["x"]))[0]) == 8
    assert await client.embed([]) == []


async def test_embeddings_batching_preserves_order():
    client = FakeEmbeddingClient(dim=4, batch_size=3)
    texts = [f"t{i}" for i in range(7)]
    vectors = await client.embed(texts)
    assert [len(b) for b in client.batches] == [3, 3, 1]
    assert vectors == [(await FakeEmbeddingClient(dim=4).embed([t]))[0] for t in texts]


async def test_llm_queue_and_calls():
    llm = FakeLLMClient(["first", Answer(text="second")])
    msgs = [Message(role="user", content="hi")]
    r1 = await llm.complete(msgs)
    assert r1.content == "first" and r1.parsed is None
    r2 = await llm.complete(msgs, response_model=Answer)
    assert r2.parsed == Answer(text="second")
    assert len(llm.calls) == 2
    assert llm.calls[1]["response_model"] is Answer
    assert llm.calls[0]["messages"] == msgs


async def test_llm_returns_llmresult_as_is():
    result = LLMResult(
        tool_calls=[ToolCall(id="1", name="search", arguments={"q": "x"})], model="m"
    )
    llm = FakeLLMClient([result])
    got = await llm.complete(
        [Message(role="user", content="q")],
        tools=[ToolSpec(name="search", description="d")],
    )
    assert got is result
    assert llm.calls[0]["tools"][0].name == "search"


async def test_llm_exhausted_queue_raises_clear_error():
    llm = FakeLLMClient(["only"])
    await llm.complete([])
    with pytest.raises(RuntimeError, match="queue is empty"):
        await llm.complete([])


def test_fakes_satisfy_protocols():
    assert isinstance(FakeLLMClient([]), LLMClient)
    assert isinstance(FakeEmbeddingClient(), EmbeddingClient)
