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
from app.core.providers import (
    build_embedding_client,
    build_llm_client,
    llm_model_name,
    validate_provider_settings,
)
from app.core.tracing import TracedLLMClient, Tracer, build_tracer
from app.retrieval.base import Retriever
from app.retrieval.factory import build_retriever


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

    def __post_init__(self) -> None:
        # Fail at startup (not on the first request) when a chosen provider has no key.
        validate_provider_settings(self.settings)

    def tracer(self) -> Tracer:
        if self._tracer is None:
            self._tracer = build_tracer(self.settings)
        return self._tracer

    def embedder(self) -> EmbeddingClient:
        if self._embedder is None:
            self._embedder = build_embedding_client(self.settings)
        return self._embedder

    def llm(self) -> LLMClient:
        if self._llm is None:
            llm: LLMClient = build_llm_client(self.settings)
            if self.tracer().enabled:
                llm = TracedLLMClient(
                    llm,
                    provider=self.settings.llm_provider,
                    prices=self.settings.llm_prices,
                    model=llm_model_name(self.settings),
                )
            self._llm = llm
        return self._llm

    def retriever(self) -> Retriever:
        if self._retriever is None:
            self._retriever = build_retriever(
                self.settings,
                session_factory=self.session_factory,
                embedder=self.embedder(),
                traced=self.tracer().enabled,
            )
        return self._retriever

    def answerer(self) -> Answerer:
        if self._answerer is None:
            from app.agent.guardrails import GuardedAnswerer

            simple = SimpleRAG(
                self.retriever(),
                self.llm(),
                k=self.settings.retrieval_top_k,
                min_evidence_score=self.settings.min_evidence_score,
            )
            inner: Answerer = simple
            if self.settings.agent_mode == "graph":
                from app.agent.graph import GraphAgent

                inner = GraphAgent(
                    self.retriever(),
                    self.llm(),
                    max_steps=self.settings.agent_max_steps,
                    min_evidence_score=self.settings.min_evidence_score,
                )
                if self.settings.llm_provider != "openai":
                    # Free models may reject tools: degrade to simple RAG instead of failing.
                    from app.agent.fallback import ToolFallbackAnswerer

                    inner = ToolFallbackAnswerer(inner, simple)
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
