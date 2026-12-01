"""Single-shot RAG: retrieve top-k chunks, ask the LLM once, build citations from real chunks."""

from collections.abc import Sequence

from pydantic import BaseModel, Field

from app.agent.prompts import REFUSAL_MESSAGE, SIMPLE_RAG_SYSTEM_PROMPT, build_user_prompt
from app.core.interfaces import LLMClient, Message
from app.core.logging import get_logger
from app.core.schemas import AskResponse, Citation, RetrievedChunk
from app.retrieval.base import Retriever

logger = get_logger(__name__)

SNIPPET_CHARS = 300


class RAGAnswer(BaseModel):
    """Structured output requested from the LLM."""

    answer: str
    cited_chunk_ids: list[str] = Field(default_factory=list)
    refused: bool = False


def make_snippet(text: str, limit: int = SNIPPET_CHARS) -> str:
    """First ``limit`` characters of a chunk, cut at a word boundary, with an ellipsis."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0] or text[:limit]
    return cut + "…"


def build_citations(cited_ids: Sequence[str], chunks: Sequence[RetrievedChunk]) -> list[Citation]:
    """Citations for the cited ids that exist in ``chunks``, in cited order, deduplicated.

    Document, page and snippet always come from the stored chunk, never from the LLM.
    """
    by_id = {c.chunk_id: c for c in chunks}
    seen: set[str] = set()
    citations: list[Citation] = []
    for cid in cited_ids:
        chunk = by_id.get(cid)
        if chunk is None or cid in seen:
            continue
        seen.add(cid)
        citations.append(
            Citation(doc=chunk.filename, page=chunk.page_number, snippet=make_snippet(chunk.text))
        )
    return citations


def refusal() -> AskResponse:
    return AskResponse(answer=REFUSAL_MESSAGE, citations=[], refused=True)


class SimpleRAG:
    """Retrieve → one structured LLM call → citations validated against the retrieved chunks."""

    def __init__(self, retriever: Retriever, llm: LLMClient, k: int = 8) -> None:
        self._retriever = retriever
        self._llm = llm
        self._k = k

    async def answer(self, question: str, fund_ids: list[str] | None = None) -> AskResponse:
        chunks = await self._retriever.search(question, self._k, fund_ids=fund_ids)
        if not chunks:
            logger.info("rag_refused", reason="no_chunks")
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
            logger.warning("rag_refused", reason="unparsed_output")
            return refusal()
        if parsed.refused:
            logger.info("rag_refused", reason="llm")
            return refusal()

        citations = build_citations(parsed.cited_chunk_ids, chunks)
        if not citations:
            # An answer that cites nothing we retrieved is not grounded.
            logger.info("rag_refused", reason="no_valid_citations", cited=parsed.cited_chunk_ids)
            return refusal()
        return AskResponse(answer=parsed.answer, citations=citations, refused=False)
