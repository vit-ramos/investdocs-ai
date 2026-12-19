import pytest

from app.api.deps import Container
from app.core.config import Settings
from app.core.fakes import FakeEmbeddingClient
from app.core.tracing import TracedRetriever
from app.retrieval import factory
from app.retrieval.bm25 import BM25Retriever
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.rerank import CrossEncoderReranker
from app.retrieval.vector import VectorRetriever


@pytest.mark.parametrize(
    ("mode", "expected"),
    [("vector", VectorRetriever), ("bm25", BM25Retriever), ("hybrid", HybridRetriever)],
)
def test_factory_creates_each_mode(mode, expected, monkeypatch):
    def unexpected_embedder(settings):
        pytest.fail("BM25 does not need an embedding client")

    monkeypatch.setattr(factory, "build_embedding_client", unexpected_embedder)
    retriever = factory.build_retriever(
        Settings(_env_file=None, reranker="none"),
        mode=mode,
        session_factory=object(),
        embedder=None if mode == "bm25" else FakeEmbeddingClient(),
    )
    assert isinstance(retriever, expected)


def test_factory_builds_lazy_bge_for_hybrid():
    retriever = factory.build_retriever(
        Settings(_env_file=None, reranker="bge"),
        session_factory=object(),
        embedder=FakeEmbeddingClient(),
    )
    assert isinstance(retriever._reranker, CrossEncoderReranker)


@pytest.mark.parametrize("mode", ["vector", "bm25"])
async def test_single_retriever_reranks_candidates_with_fund_filter(mode, monkeypatch):
    calls = []
    candidates = [object(), object()]
    reordered = candidates[::-1]

    class FakeRetriever:
        def __init__(self, *deps):
            pass

        async def search(self, query, k, fund_ids=None):
            calls.append((query, k, fund_ids))
            return candidates

    class FakeReranker:
        async def rerank(self, query, chunks, top_n):
            calls.append((query, chunks, top_n))
            return reordered[:top_n]

    def fake_cohere(settings):
        assert settings.reranker == "cohere"
        return FakeReranker()

    monkeypatch.setattr(factory, "VectorRetriever", FakeRetriever)
    monkeypatch.setattr(factory, "BM25Retriever", FakeRetriever)
    monkeypatch.setattr(factory, "build_reranker", fake_cohere)
    retriever = factory.build_retriever(
        Settings(_env_file=None, reranker="cohere"),
        mode=mode,
        session_factory=object(),
        embedder=FakeEmbeddingClient(),
    )

    assert await retriever.search("taxa", 1, ["fundo"]) == reordered[:1]
    assert calls == [("taxa", 20, ["fundo"]), ("taxa", candidates, 1)]


def test_api_caches_the_traced_hybrid(monkeypatch):
    class FakeTracer:
        enabled = True

    container = Container(
        settings=Settings(_env_file=None, reranker="none"),
        engine=None,
        session_factory=object(),
        _embedder=FakeEmbeddingClient(),
    )
    monkeypatch.setattr(container, "tracer", FakeTracer)
    retriever = container.retriever()
    assert container.retriever() is retriever
    assert isinstance(retriever, TracedRetriever)
    assert retriever._name == "retrieval"
    assert isinstance(retriever._inner, HybridRetriever)
    assert [child._name for child in retriever._inner._retrievers] == [
        "retrieval.VectorRetriever",
        "retrieval.BM25Retriever",
    ]
