"""Dependency wiring. Real clients are built lazily and cached on ``app.state.container``;
tests replace them with ``app.dependency_overrides``."""

import secrets
from dataclasses import dataclass, field
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.agent.base import Answerer
from app.agent.simple_rag import SimpleRAG
from app.core.config import Settings
from app.core.interfaces import EmbeddingClient, LLMClient
from app.core.tracing import (
    TracedLLMClient,
    TracedReranker,
    TracedRetriever,
    Tracer,
    build_tracer,
)
from app.retrieval.base import Retriever


@dataclass
class Container:
    """Process-wide singletons. Clients that need an API key are created on first use."""

    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    _embedder: EmbeddingClient | None = field(default=None, repr=False)
    _llm: LLMClient | None = field(default=None, repr=False)
    _retriever: Retriever | None = field(default=None, repr=False)
    _answerer: Answerer | None = field(default=None, repr=False)
    _tracer: Tracer | None = field(default=None, repr=False)

    def tracer(self) -> Tracer:
        if self._tracer is None:
            self._tracer = build_tracer(self.settings)
        return self._tracer

    def embedder(self) -> EmbeddingClient:
        if self._embedder is None:
            from app.core.llm_openai import OpenAIEmbeddingClient

            self._embedder = OpenAIEmbeddingClient(self.settings)
        return self._embedder

    def llm(self) -> LLMClient:
        if self._llm is None:
            from app.core.llm_openai import OpenAILLMClient

            llm: LLMClient = OpenAILLMClient(self.settings)
            self._llm = TracedLLMClient(llm) if self.tracer().enabled else llm
        return self._llm

    def retriever(self) -> Retriever:
        if self._retriever is None:
            from app.retrieval.bm25 import BM25Retriever
            from app.retrieval.hybrid import HybridRetriever
            from app.retrieval.rerank import build_reranker
            from app.retrieval.vector import VectorRetriever

            reranker = None if self.settings.reranker == "none" else build_reranker(self.settings)
            retrievers: list[Retriever] = [
                VectorRetriever(self.session_factory, self.embedder()),
                BM25Retriever(self.session_factory),
            ]
            traced = self.tracer().enabled
            if traced:
                retrievers = [
                    TracedRetriever(r, f"retrieval.{type(r).__name__}") for r in retrievers
                ]
                if reranker is not None:
                    reranker = TracedReranker(reranker)
            hybrid: Retriever = HybridRetriever(retrievers, reranker=reranker)
            self._retriever = TracedRetriever(hybrid, "retrieval") if traced else hybrid
        return self._retriever

    def answerer(self) -> Answerer:
        if self._answerer is None:
            from app.agent.guardrails import GuardedAnswerer

            inner: Answerer
            if self.settings.agent_mode == "graph":
                from app.agent.graph import GraphAgent

                inner = GraphAgent(
                    self.retriever(),
                    self.llm(),
                    max_steps=self.settings.agent_max_steps,
                    min_evidence_score=self.settings.min_evidence_score,
                )
            else:
                inner = SimpleRAG(
                    self.retriever(),
                    self.llm(),
                    k=self.settings.retrieval_top_k,
                    min_evidence_score=self.settings.min_evidence_score,
                )
            self._answerer = GuardedAnswerer(inner)
        return self._answerer


def get_container(request: Request) -> Container:
    return request.app.state.container


ContainerDep = Annotated[Container, Depends(get_container)]


def get_settings_dep(container: ContainerDep) -> Settings:
    return container.settings


def get_session_factory(container: ContainerDep) -> async_sessionmaker[AsyncSession]:
    return container.session_factory


def get_tracer(container: ContainerDep) -> Tracer:
    return container.tracer()


def get_embedder(container: ContainerDep) -> EmbeddingClient:
    return container.embedder()


def get_answerer(container: ContainerDep) -> Answerer:
    return container.answerer()


def require_admin(
    settings: Annotated[Settings, Depends(get_settings_dep)],
    x_api_key: Annotated[str | None, Header()] = None,
) -> None:
    """Reject the request unless ``X-API-Key`` equals ``ADMIN_API_KEY`` (constant-time)."""
    expected = settings.admin_api_key.get_secret_value()
    if (
        not x_api_key
        or not expected.strip()
        or (settings.app_env == "production" and expected.strip() == "change-me")
        or not secrets.compare_digest(x_api_key.encode(), expected.encode())
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or missing X-API-Key")
