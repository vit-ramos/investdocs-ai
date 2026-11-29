import os
import sys
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.core.schemas import RetrievedChunk
from app.retrieval import rerank as rerank_mod
from app.retrieval.base import Reranker
from app.retrieval.rerank import (
    CohereReranker,
    CrossEncoderReranker,
    NoopReranker,
    build_reranker,
)


def make_chunks(texts: list[str]) -> list[RetrievedChunk]:
    return [
        RetrievedChunk.model_construct(
            id=f"c{i}",
            text=t,
            score=1.0 - i / 10,
            retriever="hybrid",
            filename="f.pdf",
            fund_id="F1",
        )
        for i, t in enumerate(texts)
    ]


class FakeModel:
    def __init__(self, scores):
        self.scores = scores
        self.calls = []

    def predict(self, pairs):
        self.calls.append(pairs)
        return self.scores


class FakeCohere:
    def __init__(self, results):
        self.results = results
        self.kwargs = None

    async def rerank(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(
            results=[SimpleNamespace(index=i, relevance_score=s) for i, s in self.results]
        )


async def test_noop_keeps_order_and_truncates():
    chunks = make_chunks(["a", "b", "c"])
    out = await NoopReranker().rerank("q", chunks, 2)
    assert out == chunks[:2]
    assert await NoopReranker().rerank("q", [], 2) == []


async def test_cross_encoder_reorders():
    chunks = make_chunks(["a", "b", "c"])
    model = FakeModel([0.1, 0.9, 0.5])
    out = await CrossEncoderReranker(model=model).rerank("q", chunks, 2)
    assert [c.text for c in out] == ["b", "c"]
    assert [c.score for c in out] == [0.9, 0.5]
    assert all(c.retriever == "rerank" for c in out)
    assert model.calls == [[("q", "a"), ("q", "b"), ("q", "c")]]
    assert chunks[0].retriever == "hybrid"  # originals untouched


async def test_cross_encoder_edge_cases():
    model = FakeModel([0.5, 0.5, 0.5])
    reranker = CrossEncoderReranker(model=model)
    assert await reranker.rerank("q", [], 3) == []
    assert model.calls == []
    out = await reranker.rerank("q", make_chunks(["a", "b", "c"]), 10)
    assert [c.text for c in out] == ["a", "b", "c"]  # stable ties, top_n > len


async def test_cohere_with_fake_client():
    chunks = make_chunks(["a", "b", "c"])
    client = FakeCohere([(2, 0.8), (0, 0.3)])
    out = await CohereReranker(model="m", client=client).rerank("q", chunks, 2)
    assert [c.text for c in out] == ["c", "a"]
    assert [c.score for c in out] == [0.8, 0.3]
    assert all(c.retriever == "rerank" for c in out)
    assert client.kwargs == {
        "model": "m",
        "query": "q",
        "documents": ["a", "b", "c"],
        "top_n": 2,
    }


async def test_cohere_empty_skips_client():
    client = FakeCohere([])
    assert await CohereReranker(client=client).rerank("q", [], 2) == []
    assert client.kwargs is None


def test_build_reranker(monkeypatch):
    loaded = []
    monkeypatch.setattr(rerank_mod, "_load_cross_encoder", lambda name: loaded.append(name))
    assert isinstance(build_reranker(Settings(reranker="none")), NoopReranker)
    bge = build_reranker(Settings(reranker="bge", reranker_model="x/y"))
    assert isinstance(bge, CrossEncoderReranker) and bge.model_name == "x/y"
    assert loaded == []  # model is lazy
    # The `rerank` extra is optional (not installed in CI): stand in a fake `cohere` module.
    fake_cohere = SimpleNamespace(AsyncClientV2=lambda api_key: FakeCohere([]))
    monkeypatch.setitem(sys.modules, "cohere", fake_cohere)
    assert isinstance(
        build_reranker(Settings(reranker="cohere", cohere_api_key="k")), CohereReranker
    )


def test_all_satisfy_protocol():
    for r in (
        NoopReranker(),
        CrossEncoderReranker(model=FakeModel([])),
        CohereReranker(client=FakeCohere([])),
    ):
        assert isinstance(r, Reranker)


@pytest.mark.skipif(not os.getenv("RUN_SLOW"), reason="downloads the real bge model (~1 GB)")
async def test_real_bge_model():
    chunks = make_chunks(["A capital da França é Paris.", "Bananas são ricas em potássio."])
    out = await CrossEncoderReranker().rerank("Qual a capital da França?", chunks, 2)
    assert out[0].text.startswith("A capital")
    assert out[0].score > out[1].score
