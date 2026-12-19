"""Single-shot RAG: retrieve top-k chunks, ask the LLM once, build citations from real chunks."""

from pydantic import BaseModel, Field

from app.agent.guardrails import (  # noqa: F401 - re-exported for existing imports
    build_citations,
    finalize_answer,
    has_enough_evidence,
    make_snippet,
    refusal,
)
from app.agent.prompts import SIMPLE_RAG_SYSTEM_PROMPT, build_user_prompt
from app.core.interfaces import LLMClient, Message
from app.core.logging import get_logger
from app.core.schemas import AskResponse
from app.retrieval.base import Retriever

logger = get_logger(__name__)


class RAGAnswer(BaseModel):
    """Structured output requested from the LLM."""

    answer: str
    cited_chunk_ids: list[str] = Field(default_factory=list)
    refused: bool = False


class SimpleRAG:
    """Retrieve → one structured LLM call → citations validated against the retrieved chunks."""

    def __init__(
        self, retriever: Retriever, llm: LLMClient, k: int = 8, min_evidence_score: float = 0.0
    ) -> None:
        self._retriever = retriever
        self._llm = llm
        self._k = k
        self._min_evidence_score = min_evidence_score

    async def answer(self, question: str, fund_ids: list[str] | None = None) -> AskResponse:
        chunks = await self._retriever.search(question, self._k, fund_ids=fund_ids)
        if not has_enough_evidence(chunks, self._min_evidence_score):
            logger.info("rag_refused", reason="insufficient_evidence", chunks=len(chunks))
            return refusal()

        result = await self._llm.complete(
            [
                Message(role="system", content=SIMPLE_RAG_SYSTEM_PROMPT),
                Message(role="user", content=build_user_prompt(question, chunks)),
            ],
            response_model=RAGAnswer,
        )
        parsed = result.parsed
        if not isinstance(parsed, RAGAnswer):
            return finalize_answer(None, [], False, chunks, source="simple_rag")
        return finalize_answer(
            parsed.answer, parsed.cited_chunk_ids, parsed.refused, chunks, source="simple_rag"
        )
