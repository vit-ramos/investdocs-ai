"""Provider-neutral tracing with an optional Langfuse backend.

One trace is opened per ``/ask`` request (``Tracer.start_trace``); anything running inside it can
open child spans with the module-level :func:`span` / :func:`generation` helpers, which find the
active tracer through a ``ContextVar``. Outside a trace (or with ``LANGFUSE_ENABLED=false``) every
helper is a no-op. Tracing failures are logged and never propagate to the caller.

Instrumentation is done with wrappers (``TracedLLMClient``, ``TracedRetriever``,
``TracedReranker``) and the :func:`traced_tool` decorator, so call sites stay untouched.
"""

import functools
import inspect
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager
from contextvars import ContextVar
from typing import Any, Literal, Protocol

from pydantic import BaseModel

from app.core.config import Settings
from app.core.interfaces import LLMClient, LLMResult, Message, ToolSpec
from app.core.logging import get_logger, redact_secrets, redact_text, trace_id_var
from app.core.schemas import RetrievedChunk
from app.retrieval.base import Reranker, Retriever

logger = get_logger(__name__)

SpanKind = Literal["span", "generation", "retriever", "tool", "chain", "agent", "guardrail"]

# USD per 1M tokens: (input, output). Matched by longest model-name prefix.
PRICES_PER_MTOK: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1-nano": (0.10, 0.40),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1": (2.00, 8.00),
    # Gemini free tier (AI Studio): no charge. Override via LLM_PRICES for a paid plan.
    "gemini-": (0.0, 0.0),
}
FREE_MODEL_SUFFIX = ":free"  # OpenRouter free variants


def estimate_cost(
    model: str,
    input_tokens: int,
    output_tokens: int,
    prices: Mapping[str, tuple[float, float]] | None = None,
) -> dict[str, float] | None:
    """Estimated USD cost split into input/output/total, or ``None`` for unknown models.

    ``:free`` models cost 0; ``prices`` (per 1M tokens, longest-prefix match) extends/overrides
    the built-in table.
    """
    model = model.removeprefix("models/")
    table = {**PRICES_PER_MTOK, **(prices or {})}
    prefix = max((p for p in table if model.startswith(p)), key=len, default=None)
    if prefix is not None:
        price_in, price_out = table[prefix]
    elif model.endswith(FREE_MODEL_SUFFIX):
        price_in = price_out = 0.0
    else:
        return None
    cost_in = input_tokens * price_in / 1_000_000
    cost_out = output_tokens * price_out / 1_000_000
    return {"input": cost_in, "output": cost_out, "total": cost_in + cost_out}


# --------------------------------------------------------------------------- backend contract


class ObservationHandle(Protocol):
    """What a backend yields for each open trace/span."""

    trace_id: str | None

    def update(self, **fields: Any) -> None:
        """Set output, metadata, model, usage_details, cost_details, level, status_message."""


class TraceBackend(Protocol):
    def observe(
        self, name: str, kind: str, input: Any, metadata: dict[str, Any] | None
    ) -> AbstractContextManager[ObservationHandle]:
        """Open an observation nested under the current one (or a new root trace)."""

    def flush(self) -> None: ...

    def shutdown(self) -> None: ...


class Span:
    """Safe handle given to callers; every method swallows backend errors."""

    def __init__(self, handle: ObservationHandle | None = None) -> None:
        self._handle = handle

    @property
    def trace_id(self) -> str | None:
        return getattr(self._handle, "trace_id", None) if self._handle else None

    def update(self, **fields: Any) -> None:
        if self._handle is None:
            return
        try:
            self._handle.update(
                **redact_secrets({k: v for k, v in fields.items() if v is not None})
            )
        except Exception as exc:  # noqa: BLE001 - tracing must never break a request
            logger.warning("tracing_update_failed", error=str(exc))


_NOOP_SPAN = Span()
_current_tracer: ContextVar["Tracer | None"] = ContextVar("current_tracer", default=None)


class Tracer:
    """Opens traces and spans on a backend. With ``backend=None`` everything is a no-op."""

    def __init__(self, backend: TraceBackend | None = None) -> None:
        self._backend = backend

    @property
    def enabled(self) -> bool:
        return self._backend is not None

    @contextmanager
    def _observe(
        self, name: str, kind: str, input: Any, metadata: dict[str, Any] | None
    ) -> Iterator[Span]:
        cm: AbstractContextManager[ObservationHandle] | None = None
        span_ = _NOOP_SPAN
        try:
            if self._backend is None:
                raise RuntimeError("tracing disabled")
            cm = self._backend.observe(
                redact_text(name), kind, redact_secrets(input), redact_secrets(metadata)
            )
            span_ = Span(cm.__enter__())
        except Exception as exc:  # noqa: BLE001
            logger.warning("tracing_start_failed", name=name, error=str(exc))
            cm = None
        try:
            yield span_
        except BaseException as exc:
            if cm is not None:
                span_.update(level="ERROR", status_message=f"{type(exc).__name__}: {exc}")
                try:
                    # The backend must never auto-record the original exception or traceback.
                    cm.__exit__(None, None, None)
                except Exception as exit_exc:  # noqa: BLE001
                    logger.debug("tracing_end_failed", name=name, error=str(exit_exc))
            raise
        else:
            if cm is not None:
                try:
                    cm.__exit__(None, None, None)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("tracing_end_failed", name=name, error=str(exc))

    @contextmanager
    def start_trace(
        self, name: str, input: Any = None, metadata: dict[str, Any] | None = None
    ) -> Iterator[Span]:
        """Open the root span of a trace and make this tracer current for nested helpers."""
        if self._backend is None:
            yield _NOOP_SPAN
            return
        tracer_token = _current_tracer.set(self)
        trace_token = None
        try:
            with self._observe(name, "span", input, metadata) as root:
                trace_token = trace_id_var.set(root.trace_id)
                yield root
        finally:
            if trace_token is not None:
                trace_id_var.reset(trace_token)
            _current_tracer.reset(tracer_token)

    def flush(self) -> None:
        self._call_backend("flush")

    def shutdown(self) -> None:
        self._call_backend("shutdown")

    def _call_backend(self, method: str) -> None:
        if self._backend is None:
            return
        try:
            getattr(self._backend, method)()
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"tracing_{method}_failed", error=str(exc))


NoopTracer = Tracer  # ``Tracer()`` without a backend is the no-op tracer.


@contextmanager
def span(
    name: str,
    kind: SpanKind = "span",
    input: Any = None,
    metadata: dict[str, Any] | None = None,
    **attrs: Any,
) -> Iterator[Span]:
    """Child span of the current trace; a no-op outside a trace. ``attrs`` go to metadata."""
    tracer = _current_tracer.get()
    if tracer is None or not tracer.enabled:
        yield _NOOP_SPAN
        return
    merged = {**(metadata or {}), **attrs} or None
    with tracer._observe(name, kind, input, merged) as s:
        yield s


def generation(name: str, input: Any = None, **attrs: Any) -> AbstractContextManager[Span]:
    """Span of kind ``generation`` (an LLM call); set model/usage via ``Span.update``."""
    return span(name, "generation", input=input, **attrs)


def get_trace_id() -> str | None:
    """Trace id of the active trace, or ``None``."""
    return trace_id_var.get()


def traced_tool(name: str | None = None) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator for (async or sync) tool functions: records the arguments and the result.

    Usage: ``@traced_tool("calc")`` on the function that executes a tool call.
    """

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        tool_name = f"tool:{name or fn.__name__}"

        def _input(args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
            return _summarize({"args": list(args), **kwargs})

        if inspect.iscoroutinefunction(fn):

            @functools.wraps(fn)
            async def awrapper(*args: Any, **kwargs: Any) -> Any:
                with span(tool_name, "tool", input=_input(args, kwargs)) as s:
                    result = await fn(*args, **kwargs)
                    s.update(output=_summarize(result))
                    return result

            return awrapper

        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            with span(tool_name, "tool", input=_input(args, kwargs)) as s:
                result = fn(*args, **kwargs)
                s.update(output=_summarize(result))
                return result

        return wrapper

    return decorator


def _summarize(value: Any, limit: int = 500) -> Any:
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    if isinstance(value, dict):
        return {str(k): _summarize(v, limit) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_summarize(v, limit) for v in value[:20]]
    if isinstance(value, str):
        value = redact_text(value)
        return value[:limit] + "..." if len(value) > limit else value
    if isinstance(value, int | float | bool | str) or value is None:
        return value
    return redact_text(repr(value))[:limit]


# --------------------------------------------------------------------------- wrappers


class TracedLLMClient:
    """``LLMClient`` wrapper recording a generation span with model, tokens and cost."""

    def __init__(
        self,
        inner: LLMClient,
        name: str = "llm.complete",
        *,
        provider: str | None = None,
        prices: Mapping[str, tuple[float, float]] | None = None,
        model: str | None = None,
    ) -> None:
        self._inner = inner
        self._name = name
        self._provider = provider
        self._prices = prices
        self._model = model

    async def complete(
        self,
        messages: list[Message],
        *,
        response_model: type[BaseModel] | None = None,
        tools: list[ToolSpec] | None = None,
    ) -> LLMResult:
        meta: dict[str, Any] = {}
        if self._provider:
            meta["provider"] = self._provider
        if self._model:
            meta["configured_model"] = self._model
        if response_model is not None:
            meta["response_model"] = response_model.__name__
        if tools:
            meta["tools"] = [t.name for t in tools]
        with generation(
            self._name,
            input=[
                {"role": m.role, "content": _summarize(m.content or "", 2000)} for m in messages
            ],
            **meta,
        ) as s:
            result = await self._inner.complete(
                messages, response_model=response_model, tools=tools
            )
            usage = result.usage
            output = (
                result.parsed
                if result.parsed is not None
                else {"content": result.content, "tool_calls": result.tool_calls}
            )
            s.update(
                output=_summarize(output),
                model=result.model or None,
                usage_details={"input": usage.input_tokens, "output": usage.output_tokens},
                cost_details=estimate_cost(
                    result.model, usage.input_tokens, usage.output_tokens, self._prices
                ),
            )
            return result


def _top_scores(chunks: list[RetrievedChunk], n: int = 5) -> list[dict[str, Any]]:
    return [{"chunk_id": c.chunk_id, "score": round(c.score, 4)} for c in chunks[:n]]


class TracedRetriever:
    """``Retriever`` wrapper recording a retriever span."""

    def __init__(self, inner: Retriever, name: str = "retrieval") -> None:
        self._inner = inner
        self._name = name

    async def search(
        self, query: str, k: int, fund_ids: list[str] | None = None
    ) -> list[RetrievedChunk]:
        with span(
            self._name, "retriever", input={"query": query, "k": k, "fund_ids": fund_ids}
        ) as s:
            results = await self._inner.search(query, k, fund_ids=fund_ids)
            s.update(output={"count": len(results), "top_scores": _top_scores(results)})
            return results


class TracedReranker:
    """``Reranker`` wrapper recording a rerank span."""

    def __init__(self, inner: Reranker, name: str = "rerank") -> None:
        self._inner = inner
        self._name = name

    async def rerank(
        self, query: str, chunks: list[RetrievedChunk], top_n: int
    ) -> list[RetrievedChunk]:
        with span(
            self._name, "span", input={"query": query, "candidates": len(chunks), "top_n": top_n}
        ) as s:
            results = await self._inner.rerank(query, chunks, top_n)
            s.update(output={"count": len(results), "top_scores": _top_scores(results)})
            return results


# --------------------------------------------------------------------------- Langfuse backend


class _LangfuseHandle:
    def __init__(self, obs: Any, trace_id: str | None) -> None:
        self._obs = obs
        self.trace_id = trace_id

    def update(self, **fields: Any) -> None:
        self._obs.update(**fields)


class LangfuseBackend:
    """Langfuse SDK v3+ (OpenTelemetry based). The SDK is imported lazily."""

    def __init__(self, settings: Settings) -> None:
        from langfuse import Langfuse

        self._client = Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key.get_secret_value(),
            host=settings.langfuse_host,
        )

    @contextmanager
    def observe(
        self, name: str, kind: str, input: Any, metadata: dict[str, Any] | None
    ) -> Iterator[_LangfuseHandle]:
        with self._client.start_as_current_observation(
            name=name, as_type=kind, input=input, metadata=metadata
        ) as obs:
            yield _LangfuseHandle(obs, self._client.get_current_trace_id())

    def flush(self) -> None:
        self._client.flush()

    def shutdown(self) -> None:
        self._client.shutdown()


def build_tracer(settings: Settings) -> Tracer:
    """Langfuse-backed tracer when enabled and configured; otherwise a no-op tracer."""
    if not settings.langfuse_enabled:
        return Tracer()
    try:
        return Tracer(LangfuseBackend(settings))
    except Exception as exc:  # noqa: BLE001 - never block startup on tracing
        logger.warning("tracing_init_failed", error=str(exc))
        return Tracer()
