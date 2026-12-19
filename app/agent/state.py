"""State carried through the agent graph."""

from typing import TypedDict

from pydantic import BaseModel, Field

from app.core.interfaces import Message
from app.core.schemas import AskResponse, RetrievedChunk


class AgentAnswer(BaseModel):
    """Structured output requested from the LLM in the final ``answer`` node."""

    answer: str
    cited_chunk_ids: list[str] = Field(default_factory=list)
    refused: bool = False


class AgentState(TypedDict):
    """Graph state. Nodes return partial updates that replace the given keys.

    ``chunks`` accumulates every ``RetrievedChunk`` returned by any tool, keyed by
    ``chunk_id`` in first-seen order: citations can only point to these chunks.
    ``calc_results`` keeps the text of every successful ``calc`` call for the final answer.
    ``steps`` counts ``act`` iterations (LLM calls with tools).
    """

    question: str
    fund_ids: list[str] | None
    messages: list[Message]
    chunks: dict[str, RetrievedChunk]
    calc_results: list[str]
    steps: int
    final: AskResponse | None


def initial_state(question: str, fund_ids: list[str] | None, messages: list[Message]) -> AgentState:
    return AgentState(
        question=question,
        fund_ids=fund_ids,
        messages=messages,
        chunks={},
        calc_results=[],
        steps=0,
        final=None,
    )
