"""OpenAI implementations of ``EmbeddingClient`` and ``LLMClient``."""

import json
from typing import Any

import openai
from openai import AsyncOpenAI
from pydantic import BaseModel
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_exponential

from app.core.config import Settings
from app.core.interfaces import LLMResult, Message, ToolCall, ToolSpec, Usage
from app.core.logging import get_logger

logger = get_logger(__name__)


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, openai.RateLimitError | openai.APITimeoutError | openai.APIConnectionError):
        return True
    return isinstance(exc, openai.APIStatusError) and exc.status_code >= 500


def _retrying(max_attempts: int, wait_multiplier: float) -> AsyncRetrying:
    return AsyncRetrying(
        stop=stop_after_attempt(max_attempts),
        wait=wait_exponential(multiplier=wait_multiplier, min=0, max=20),
        retry=retry_if_exception(_is_retryable),
        reraise=True,
    )


def _make_client(settings: Settings) -> AsyncOpenAI:
    # SDK-level retries are disabled: retries are handled here.
    return AsyncOpenAI(api_key=settings.openai_api_key.get_secret_value(), max_retries=0)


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
    ) -> None:
        self._client = client or _make_client(settings)
        self._model = settings.embedding_model
        self._dim = settings.embedding_dim
        self.batch_size = batch_size
        self._max_attempts = max_attempts
        self._wait_multiplier = wait_multiplier

    @property
    def dim(self) -> int:
        return self._dim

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
            out.extend(list(d.embedding) for d in data)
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


class OpenAILLMClient:
    """Chat completions with structured output, tool calling and retries."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: AsyncOpenAI | None = None,
        max_attempts: int = 3,
        wait_multiplier: float = 1.0,
    ) -> None:
        self._client = client or _make_client(settings)
        self._model = settings.openai_model
        self._max_attempts = max_attempts
        self._wait_multiplier = wait_multiplier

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

        async for attempt in _retrying(self._max_attempts, self._wait_multiplier):
            with attempt:
                if response_model is not None:
                    resp = await self._client.chat.completions.parse(
                        response_format=response_model, **kwargs
                    )
                else:
                    resp = await self._client.chat.completions.create(**kwargs)

        message = resp.choices[0].message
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
            parsed=getattr(message, "parsed", None) if response_model is not None else None,
            tool_calls=tool_calls,
            usage=usage,
            model=resp.model,
        )
