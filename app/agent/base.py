"""Contract shared by the answering pipelines (simple RAG and the agent graph)."""

from typing import Protocol, runtime_checkable

from app.core.schemas import AskResponse


@runtime_checkable
class Answerer(Protocol):
    async def answer(self, question: str, fund_ids: list[str] | None = None) -> AskResponse: ...
