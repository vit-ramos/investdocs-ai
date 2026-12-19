"""Deterministic in-memory fakes for tests (no network)."""

import hashlib
import math
import random
from typing import Any

from pydantic import BaseModel

from app.core.interfaces import LLMResult, Message, ToolSpec, Usage


class FakeEmbeddingClient:
    """Hash-seeded embeddings: equal texts give equal L2-normalized vectors."""

    def __init__(self, dim: int = 1536, batch_size: int = 100) -> None:
        self._dim = dim
        self.batch_size = batch_size
        self.batches: list[list[str]] = []

    @property
    def dim(self) -> int:
        return self._dim

    def _vector(self, text: str) -> list[float]:
        seed = int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest(), "big")
        rng = random.Random(seed)
        vec = [rng.gauss(0.0, 1.0) for _ in range(self._dim)]
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [x / norm for x in vec]

    async def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i : i + self.batch_size]
            self.batches.append(batch)
            out.extend(self._vector(t) for t in batch)
        return out


class FakeLLMClient:
    """Returns pre-programmed responses in FIFO order and records every call."""

    def __init__(
        self, responses: list[LLMResult | BaseModel | str], model: str = "fake-llm"
    ) -> None:
        self._responses = list(responses)
        self.model = model
        self.calls: list[dict[str, Any]] = []

    async def complete(
        self,
        messages: list[Message],
        *,
        response_model: type[BaseModel] | None = None,
        tools: list[ToolSpec] | None = None,
    ) -> LLMResult:
        self.calls.append({"messages": messages, "response_model": response_model, "tools": tools})
        if not self._responses:
            raise RuntimeError(
                f"FakeLLMClient response queue is empty (call #{len(self.calls)}); "
                "add more responses to the fake."
            )
        item = self._responses.pop(0)
        if isinstance(item, LLMResult):
            return item
        usage = Usage()
        if isinstance(item, BaseModel):
            parsed = item if response_model is not None else None
            return LLMResult(
                content=item.model_dump_json(), parsed=parsed, usage=usage, model=self.model
            )
        return LLMResult(content=item, usage=usage, model=self.model)
