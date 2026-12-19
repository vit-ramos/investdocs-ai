"""Factories choosing the LLM / embedding client from settings.

OpenRouter and Gemini both expose OpenAI-compatible endpoints, so they reuse
``OpenAILLMClient`` / ``OpenAIEmbeddingClient`` with a different ``base_url``, key, model and
headers. ``local`` embeddings run in-process with ``fastembed`` (extra ``local-embed``).
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from openai import APIError, APIStatusError
from pydantic import BaseModel, SecretStr

from app.core.config import ChatProvider, Settings
from app.core.interfaces import EmbeddingClient, LLMClient, LLMResult, Message, ToolSpec
from app.core.llm_openai import (
    OpenAIEmbeddingClient,
    OpenAILLMClient,
    fit_embedding,
    make_client,
)
from app.core.logging import get_logger

logger = get_logger(__name__)


class ProviderConfigError(ValueError):
    """The selected provider is missing required configuration."""


class ByokProviderError(Exception):
    def __init__(
        self, status: int, code: str, message: str, retry_after: str | None = None
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.retry_after = retry_after


def _byok_error(exc: APIError) -> ByokProviderError:
    status = exc.status_code if isinstance(exc, APIStatusError) else None
    detail = str(exc.body).lower()
    if status in {401, 403} or "api_key_invalid" in detail or "api key not valid" in detail:
        return ByokProviderError(
            401,
            "byok_invalid_key",
            "O provedor recusou sua chave. Verifique a chave e as permissões.",
        )
    if status == 402 or (
        status == 429
        and any(
            signal in detail
            for signal in (
                "insufficient_quota",
                "billing_hard_limit",
                "perday",
                "per day",
                "daily quota",
                "daily limit",
                "insufficient credits",
            )
        )
    ):
        return ByokProviderError(
            402, "byok_quota", "Os créditos ou a cota da sua chave acabaram. Confira no provedor."
        )
    if isinstance(exc, APIStatusError) and status == 429:
        retry = exc.response.headers.get("retry-after", "")
        return ByokProviderError(
            429,
            "byok_rate_limited",
            "O provedor limitou as requisições da sua chave. Aguarde e tente novamente.",
            retry if retry.isascii() and retry.isdecimal() and len(retry) <= 6 else None,
        )
    return ByokProviderError(
        502, "byok_provider_error", "O provedor não conseguiu responder com o modelo escolhido."
    )


class _ByokLLM:
    def __init__(self, inner: LLMClient) -> None:
        self._inner = inner

    async def complete(
        self,
        messages: list[Message],
        *,
        response_model: type[BaseModel] | None = None,
        tools: list[ToolSpec] | None = None,
    ) -> LLMResult:
        try:
            return await self._inner.complete(messages, response_model=response_model, tools=tools)
        except APIError as exc:
            error = _byok_error(exc)
        # Raise outside the handler so the upstream exception is not chained to the safe error.
        raise error


def _require(key_name: str, value: str, provider: str, role: str) -> str:
    if not value.strip():
        raise ProviderConfigError(
            f"{role}_PROVIDER={provider} requires {key_name} to be set "
            f"(see docs/providers.md for how to get a free key)"
        )
    return value


def validate_provider_settings(settings: Settings, *, chat: bool = True) -> None:
    """Fail fast with a clear message when a non-default provider lacks its API key."""
    if chat and settings.llm_provider == "openrouter":
        _require(
            "OPENROUTER_API_KEY",
            settings.openrouter_api_key.get_secret_value(),
            "openrouter",
            "LLM",
        )
    elif chat and settings.llm_provider == "gemini":
        _require("GEMINI_API_KEY", settings.gemini_api_key.get_secret_value(), "gemini", "LLM")
    if settings.embedding_provider == "gemini":
        _require(
            "GEMINI_API_KEY", settings.gemini_api_key.get_secret_value(), "gemini", "EMBEDDING"
        )


def has_demo_key(settings: Settings) -> bool:
    keys = {
        "openai": settings.openai_api_key,
        "openrouter": settings.openrouter_api_key,
        "gemini": settings.gemini_api_key,
    }
    return bool(keys[settings.llm_provider].get_secret_value().strip())


def llm_model_name(settings: Settings) -> str:
    return {
        "openai": settings.openai_model,
        "openrouter": settings.openrouter_model,
        "gemini": settings.gemini_model,
    }[settings.llm_provider]


def embedding_model_name(settings: Settings) -> str:
    return {
        "openai": settings.embedding_model,
        "gemini": settings.gemini_embedding_model,
        "local": settings.local_embedding_model,
    }[settings.embedding_provider]


def openrouter_headers(settings: Settings) -> dict[str, str]:
    headers: dict[str, str] = {}
    if settings.openrouter_http_referer:
        headers["HTTP-Referer"] = settings.openrouter_http_referer
    if settings.openrouter_app_title:
        headers["X-Title"] = settings.openrouter_app_title
    return headers


@asynccontextmanager
async def build_byok_llm(
    settings: Settings, provider: ChatProvider, model: str, api_key: SecretStr
) -> AsyncIterator[LLMClient]:
    """Own one SDK and connection pool for the lifetime of this question."""
    base_url = {
        "openai": "https://api.openai.com/v1",
        "openrouter": "https://openrouter.ai/api/v1",
        "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
    }[provider]
    headers = openrouter_headers(settings) if provider == "openrouter" else None
    sdk = make_client(api_key.get_secret_value(), base_url, headers)
    async with sdk:
        yield _ByokLLM(
            OpenAILLMClient(settings, client=sdk, model=model, provider=provider, max_attempts=1)
        )


def build_llm_client(settings: Settings, **kwargs: Any) -> LLMClient:
    """``kwargs`` are forwarded to ``OpenAILLMClient`` (tests inject ``client``/waits)."""
    provider = settings.llm_provider
    if provider == "openai":
        return OpenAILLMClient(settings, provider="openai", **kwargs)
    validate_provider_settings(settings)
    if provider == "openrouter":
        sdk = make_client(
            settings.openrouter_api_key.get_secret_value(),
            settings.openrouter_base_url,
            openrouter_headers(settings),
        )
    else:
        sdk = make_client(settings.gemini_api_key.get_secret_value(), settings.gemini_base_url)
    kwargs.setdefault("client", sdk)
    return OpenAILLMClient(settings, model=llm_model_name(settings), provider=provider, **kwargs)


class LocalEmbeddingClient:
    """In-process multilingual embeddings via fastembed, fitted to ``embedding_dim``."""

    def __init__(self, settings: Settings, *, model: Any | None = None) -> None:
        self._name = settings.local_embedding_model
        self._dim = settings.embedding_dim
        self._model = model

    @property
    def dim(self) -> int:
        return self._dim

    @property
    def model(self) -> str:
        return self._name

    def _load(self) -> Any:
        if self._model is None:
            try:
                from fastembed import TextEmbedding
            except ImportError as exc:
                raise ProviderConfigError(
                    "EMBEDDING_PROVIDER=local requires the optional extra: "
                    "uv sync --extra local-embed"
                ) from exc
            self._model = TextEmbedding(self._name)
        return self._model

    def _embed_sync(self, texts: list[str]) -> list[list[float]]:
        # Zero-padding to the column size keeps cosine similarity unchanged.
        return [
            fit_embedding([float(x) for x in vec], self._dim, normalize=True)
            for vec in self._load().embed(texts)
        ]

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return await asyncio.to_thread(self._embed_sync, texts)


def build_embedding_client(
    settings: Settings, batch_size: int = 100, **kwargs: Any
) -> EmbeddingClient:
    provider = settings.embedding_provider
    if provider == "local":
        client: EmbeddingClient = LocalEmbeddingClient(settings, **kwargs)
    elif provider == "gemini":
        validate_provider_settings(settings, chat=False)
        kwargs.setdefault(
            "client",
            make_client(settings.gemini_api_key.get_secret_value(), settings.gemini_base_url),
        )
        # gemini-embedding-001 only returns normalized vectors at 3072 dims.
        client = OpenAIEmbeddingClient(
            settings,
            batch_size=min(batch_size, 100),
            model=settings.gemini_embedding_model,
            normalize=True,
            **kwargs,
        )
    else:
        if "client" not in kwargs and not settings.openai_api_key.get_secret_value():
            raise ProviderConfigError(
                "EMBEDDING_PROVIDER=openai requires OPENAI_API_KEY; set EMBEDDING_PROVIDER=gemini "
                "or local to use free embeddings (see docs/providers.md)"
            )
        client = OpenAIEmbeddingClient(settings, batch_size=batch_size, **kwargs)
    logger.info(
        "embedding_client_ready",
        provider=provider,
        model=embedding_model_name(settings),
        dim=settings.embedding_dim,
    )
    return client
