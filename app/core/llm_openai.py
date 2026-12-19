"""OpenAI implementations of ``EmbeddingClient`` and ``LLMClient``."""

import json
import math
import re
from collections.abc import Mapping
from typing import Any

import openai
from openai import AsyncOpenAI
from pydantic import BaseModel, ValidationError
from tenacity import (
    AsyncRetrying,
    RetryCallState,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from app.core.config import Settings
from app.core.interfaces import LLMResult, Message, ToolCall, ToolSpec, Usage
from app.core.logging import get_logger

logger = get_logger(__name__)


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, openai.RateLimitError | openai.APITimeoutError | openai.APIConnectionError):
        return True
    return isinstance(exc, openai.APIStatusError) and exc.status_code >= 500


MAX_RETRY_AFTER = 60.0


class ToolsNotSupportedError(RuntimeError):
    """The provider/model rejected the ``tools`` parameter (common on free models)."""


def _retry_after(exc: BaseException) -> float | None:
    """Seconds from a ``Retry-After`` header (numeric form only), if present."""
    response = getattr(exc, "response", None)
    raw = response.headers.get("retry-after") if response is not None else None
    try:
        value = float(raw) if raw is not None else None
    except ValueError:
        return None
    return value if value is not None and value >= 0 else None


def _retrying(max_attempts: int, wait_multiplier: float) -> AsyncRetrying:
    backoff = wait_exponential(multiplier=wait_multiplier, min=0, max=20)

    def wait(state: RetryCallState) -> float:
        delay = backoff(state)
        exc = state.outcome.exception() if state.outcome is not None else None
        hinted = _retry_after(exc) if exc is not None else None
        # Respect Retry-After (free tiers return 429 often), bounded so a request never hangs.
        return min(max(delay, hinted), MAX_RETRY_AFTER) if hinted is not None else delay

    return AsyncRetrying(
        stop=stop_after_attempt(max_attempts),
        wait=wait,
        retry=retry_if_exception(_is_retryable),
        reraise=True,
    )


def make_client(
    api_key: str, base_url: str | None = None, headers: Mapping[str, str] | None = None
) -> AsyncOpenAI:
    # SDK-level retries are disabled: retries are handled here.
    return AsyncOpenAI(
        api_key=api_key, base_url=base_url, default_headers=dict(headers or {}), max_retries=0
    )


def _make_client(settings: Settings) -> AsyncOpenAI:
    return make_client(settings.openai_api_key.get_secret_value())


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec] if norm > 0 else vec


def fit_embedding(vec: list[float], dim: int, *, normalize: bool) -> list[float]:
    """Adapt a vector to the ``dim`` of the database column.

    Longer vectors are truncated (Matryoshka-style) and renormalized; shorter ones are
    zero-padded, which preserves cosine similarity (dot products and norms are unchanged).
    """
    out = list(vec)
    truncated = len(out) > dim
    if truncated:
        out = out[:dim]
    elif len(out) < dim:
        out.extend([0.0] * (dim - len(out)))
    return _l2_normalize(out) if (normalize or truncated) else out


class OpenAIEmbeddingClient:
    """Embeds texts with the OpenAI embeddings API, in batches."""

    def __init__(
        self,
        settings: Settings,
        batch_size: int = 100,
        *,
        client: AsyncOpenAI | None = None,
        max_attempts: int = 3,
        wait_multiplier: float = 1.0,
        model: str | None = None,
        normalize: bool = False,
    ) -> None:
        self._client = client or _make_client(settings)
        self._model = model or settings.embedding_model
        self._dim = settings.embedding_dim
        self._normalize = normalize
        self.batch_size = batch_size
        self._max_attempts = max_attempts
        self._wait_multiplier = wait_multiplier

    @property
    def dim(self) -> int:
        return self._dim

    @property
    def model(self) -> str:
        return self._model

    async def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i : i + self.batch_size]
            async for attempt in _retrying(self._max_attempts, self._wait_multiplier):
                with attempt:
                    resp = await self._client.embeddings.create(
                        model=self._model, input=batch, dimensions=self._dim
                    )
            data = sorted(resp.data, key=lambda d: d.index)
            out.extend(
                fit_embedding(list(d.embedding), self._dim, normalize=self._normalize) for d in data
            )
        return out


def _parse_arguments(tool: str, raw: str | None) -> dict[str, Any]:
    """Decode tool-call arguments; malformed or non-object JSON becomes ``{}`` so the tool's
    own validation reports the problem back to the model instead of failing the request."""
    try:
        value = json.loads(raw or "{}")
    except json.JSONDecodeError:
        logger.warning("tool_arguments_invalid_json", tool=tool)
        return {}
    return value if isinstance(value, dict) else {}


def _to_openai_message(msg: Message) -> dict[str, Any]:
    out: dict[str, Any] = {"role": msg.role, "content": msg.content}
    if msg.tool_call_id is not None:
        out["tool_call_id"] = msg.tool_call_id
    if msg.tool_calls:
        out["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
            }
            for tc in msg.tool_calls
        ]
    return out


def _to_openai_tool(tool: ToolSpec) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters,
        },
    }


_TOOLS_ERROR = re.compile(r"\btools?\b|function[ _]call|tool_choice", re.IGNORECASE)
_SCHEMA_ERROR = re.compile(r"response_format|json_schema|structured|json mode", re.IGNORECASE)
_REJECTION = (openai.BadRequestError, openai.NotFoundError, openai.UnprocessableEntityError)

JSON_FALLBACK_INSTRUCTION = (
    "Responda APENAS com um objeto JSON válido (sem markdown, sem texto extra) que siga este "
    "JSON Schema:\n{schema}"
)


def _extract_json(text: str) -> str:
    """Strip markdown fences / surrounding prose from a model's JSON answer."""
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text


class OpenAILLMClient:
    """Chat completions with structured output, tool calling and retries.

    Also serves any OpenAI-compatible endpoint (OpenRouter, Gemini): inject ``client`` built
    with the right ``base_url``/headers and pass ``model``. Free models often reject ``tools``
    (raised as ``ToolsNotSupportedError``) or ``response_format`` (falls back to a JSON prompt
    validated with Pydantic, one retry).
    """

    def __init__(
        self,
        settings: Settings,
        *,
        client: AsyncOpenAI | None = None,
        max_attempts: int = 3,
        wait_multiplier: float = 1.0,
        model: str | None = None,
        provider: str = "openai",
    ) -> None:
        self._client = client or _make_client(settings)
        self._model = model or settings.openai_model
        self.provider = provider
        self._max_attempts = max_attempts
        self._wait_multiplier = wait_multiplier

    async def _call(self, kwargs: dict[str, Any], response_model: type[BaseModel] | None) -> Any:
        async for attempt in _retrying(self._max_attempts, self._wait_multiplier):
            with attempt:
                if response_model is not None:
                    resp = await self._client.chat.completions.parse(
                        response_format=response_model, **kwargs
                    )
                else:
                    resp = await self._client.chat.completions.create(**kwargs)
        return resp

    async def _json_prompt_fallback(
        self, kwargs: dict[str, Any], response_model: type[BaseModel]
    ) -> tuple[Any, BaseModel]:
        """Ask for JSON in the prompt and validate with Pydantic; one retry on invalid output."""
        schema = json.dumps(response_model.model_json_schema(), ensure_ascii=False)
        messages = [
            *kwargs["messages"],
            {"role": "system", "content": JSON_FALLBACK_INSTRUCTION.format(schema=schema)},
        ]
        last: ValidationError | None = None
        for _ in range(2):
            resp = await self._call({**kwargs, "messages": messages}, None)
            content = resp.choices[0].message.content or ""
            try:
                return resp, response_model.model_validate_json(_extract_json(content))
            except ValidationError as exc:
                last = exc
                messages = [
                    *messages,
                    {"role": "assistant", "content": content},
                    {
                        "role": "user",
                        "content": f"JSON inválido ({exc.error_count()} erros). "
                        "Corrija e responda somente com o JSON.",
                    },
                ]
        assert last is not None
        raise last

    async def complete(
        self,
        messages: list[Message],
        *,
        response_model: type[BaseModel] | None = None,
        tools: list[ToolSpec] | None = None,
    ) -> LLMResult:
        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": [_to_openai_message(m) for m in messages],
        }
        if tools:
            kwargs["tools"] = [_to_openai_tool(t) for t in tools]

        parsed: BaseModel | None = None
        try:
            resp = await self._call(kwargs, response_model)
        except _REJECTION as exc:
            text = str(exc)
            if tools and _TOOLS_ERROR.search(text):
                logger.warning("tools_not_supported", provider=self.provider, model=self._model)
                raise ToolsNotSupportedError(text) from exc
            if response_model is None or not _SCHEMA_ERROR.search(text):
                raise
            logger.warning("structured_output_fallback", provider=self.provider, model=self._model)
            resp, parsed = await self._json_prompt_fallback(kwargs, response_model)

        message = resp.choices[0].message
        if response_model is not None and parsed is None:
            parsed = getattr(message, "parsed", None)
        tool_calls = [
            ToolCall(
                id=tc.id,
                name=tc.function.name,
                arguments=_parse_arguments(tc.function.name, tc.function.arguments),
            )
            for tc in (message.tool_calls or [])
            if tc.type == "function"
        ]
        usage = Usage(
            input_tokens=resp.usage.prompt_tokens if resp.usage else 0,
            output_tokens=resp.usage.completion_tokens if resp.usage else 0,
        )
        return LLMResult(
            content=message.content,
            parsed=parsed,
            tool_calls=tool_calls,
            usage=usage,
            model=resp.model,
        )
