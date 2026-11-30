"""Rerankers: reorder candidate chunks by relevance to the query."""

import asyncio
from functools import lru_cache
from typing import Any

from app.core.config import Settings
from app.core.schemas import RetrievedChunk
from app.retrieval.base import Reranker

_EXTRA_HINT = "Install the optional extra with `uv sync --extra rerank`."


def _rescore(chunks: list[RetrievedChunk], scores: list[float], top_n: int) -> list[RetrievedChunk]:
    """Sort chunks by score (descending, stable on ties) and keep the best `top_n`."""
    order = sorted(range(len(chunks)), key=lambda i: scores[i], reverse=True)
    return [
        chunks[i].model_copy(update={"score": float(scores[i]), "retriever": "rerank"})
        for i in order[: max(top_n, 0)]
    ]


class NoopReranker:
    """Keeps the incoming order and returns the first `top_n` chunks."""

    async def rerank(
        self, query: str, chunks: list[RetrievedChunk], top_n: int
    ) -> list[RetrievedChunk]:
        return list(chunks[: max(top_n, 0)])


@lru_cache(maxsize=4)
def _load_cross_encoder(model_name: str) -> Any:
    try:
        from sentence_transformers import CrossEncoder
    except ImportError as exc:
        raise RuntimeError(
            f"sentence-transformers is not installed, required by the 'bge' reranker. {_EXTRA_HINT}"
        ) from exc
    return CrossEncoder(model_name)


class CrossEncoderReranker:
    """Cross-encoder reranker (default: BAAI/bge-reranker-base via sentence-transformers).

    The model is loaded lazily once per model name. Pass `model` (any object with
    `predict(pairs) -> list[float]`) to inject a fake in tests.
    """

    def __init__(self, model_name: str = "BAAI/bge-reranker-base", model: Any | None = None):
        self.model_name = model_name
        self._model = model

    def _get_model(self) -> Any:
        if self._model is None:
            self._model = _load_cross_encoder(self.model_name)
        return self._model

    async def rerank(
        self, query: str, chunks: list[RetrievedChunk], top_n: int
    ) -> list[RetrievedChunk]:
        if not chunks:
            return []
        pairs = [(query, c.text) for c in chunks]

        def _predict() -> list[float]:
            return [float(s) for s in self._get_model().predict(pairs)]

        scores = await asyncio.get_running_loop().run_in_executor(None, _predict)
        return _rescore(chunks, scores, top_n)


class CohereReranker:
    """Reranker backed by Cohere's rerank API. Pass `client` to inject a fake in tests."""

    def __init__(
        self,
        api_key: str = "",
        model: str = "rerank-multilingual-v3.0",
        client: Any | None = None,
    ):
        self.model = model
        if client is None:
            try:
                import cohere
            except ImportError as exc:
                raise RuntimeError(
                    f"cohere is not installed, required by the 'cohere' reranker. {_EXTRA_HINT}"
                ) from exc
            client = cohere.AsyncClientV2(api_key=api_key)
        self._client = client

    async def rerank(
        self, query: str, chunks: list[RetrievedChunk], top_n: int
    ) -> list[RetrievedChunk]:
        if not chunks:
            return []
        response = await self._client.rerank(
            model=self.model,
            query=query,
            documents=[c.text for c in chunks],
            top_n=min(max(top_n, 0), len(chunks)),
        )
        return [
            chunks[r.index].model_copy(
                update={"score": float(r.relevance_score), "retriever": "rerank"}
            )
            for r in response.results
        ]


def build_reranker(settings: Settings) -> Reranker:
    """Build the reranker selected by `settings.reranker`."""
    if settings.reranker == "bge":
        return CrossEncoderReranker(settings.reranker_model)
    if settings.reranker == "cohere":
        return CohereReranker(
            settings.cohere_api_key.get_secret_value(), settings.cohere_rerank_model
        )
    return NoopReranker()
