"""Mandatory post/pre-processing applied to every answer, whatever pipeline produced it.

Rules:
1. Every cited chunk id must belong to the chunks actually retrieved; others are dropped.
2. A non-refused answer without any valid citation becomes a refusal.
3. If the best evidence score is below ``min_evidence_score`` the question is refused before
   the answer LLM call (0 disables the check; the scale depends on the retriever/reranker,
   so the threshold is calibrated with the refusal eval, T17).
4. Requests for personalized investment advice get a fixed refusal, before any retrieval.
5. Refusals always use the standard Portuguese messages from ``prompts``.
"""

import re
import unicodedata
from collections.abc import Sequence

from app.agent.base import Answerer
from app.agent.prompts import ADVICE_REFUSAL_MESSAGE, REFUSAL_MESSAGE
from app.core.logging import get_logger
from app.core.schemas import AskResponse, Citation, RetrievedChunk

logger = get_logger(__name__)

SNIPPET_CHARS = 300

# Matched against the lowercased question without accents.
_ADVICE_PATTERNS = [
    r"\b(devo|deveria|devemos|deveriamos)\s+(eu\s+)?(investir|aplicar|comprar|vender|resgatar|"
    r"sair|entrar|colocar|trocar|migrar|manter)\b",
    r"\bvale\s+a\s+pena\s+(investir|aplicar|comprar|entrar|manter|resgatar)\b",
    r"\bcompensa\s+(investir|aplicar|comprar|entrar)\b",
    r"\b(voce|vc|tu)\s+(me\s+)?(recomenda|indica|sugere)\b",
    r"\bme\s+(recomend|indic|sugir)\w*",
    r"\bqual\s+(e\s+)?(o\s+)?melhor\s+(fundo|investimento|opcao|aplicacao)\b",
    r"\b(qual|que)\s+fundo\s+(eu\s+)?(devo|deveria|escolho|escolher)\b",
    r"\bonde\s+(eu\s+)?(devo|deveria|posso)\s+(investir|aplicar|colocar)\b",
    r"\be\s+(um\s+)?bom\s+(investimento|negocio)\b",
    r"\bem\s+qual\s+(fundo\s+)?(eu\s+)?(devo|deveria)\b",
]
_ADVICE_RE = re.compile("|".join(f"(?:{p})" for p in _ADVICE_PATTERNS))


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def is_personal_advice_request(question: str) -> bool:
    """True for questions asking what *the user* should do with their money."""
    return _ADVICE_RE.search(_normalize(question)) is not None


def refusal() -> AskResponse:
    """Standard refusal for missing/insufficient evidence."""
    return AskResponse(answer=REFUSAL_MESSAGE, citations=[], refused=True)


def advice_refusal() -> AskResponse:
    """Standard refusal for personalized investment advice."""
    return AskResponse(answer=ADVICE_REFUSAL_MESSAGE, citations=[], refused=True)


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


def has_enough_evidence(chunks: Sequence[RetrievedChunk], min_score: float) -> bool:
    """Rule 3: some chunk was retrieved and the best score reaches ``min_score``."""
    if not chunks:
        return False
    return min_score <= 0 or max(c.score for c in chunks) >= min_score


def finalize_answer(
    answer: str | None,
    cited_ids: Sequence[str],
    refused: bool,
    chunks: Sequence[RetrievedChunk],
    *,
    source: str = "answer",
) -> AskResponse:
    """Rules 1, 2 and 5: turn a model answer into a validated ``AskResponse``.

    ``answer=None`` means the model output could not be parsed.
    """
    if answer is None:
        logger.warning("guardrail_refused", source=source, reason="unparsed_output")
        return refusal()
    if refused:
        logger.info("guardrail_refused", source=source, reason="model_refused")
        return refusal()
    citations = build_citations(cited_ids, chunks)
    dropped = [cid for cid in cited_ids if cid not in {c.chunk_id for c in chunks}]
    if dropped:
        logger.info("guardrail_dropped_citations", source=source, dropped=dropped)
    if not citations:
        logger.info("guardrail_refused", source=source, reason="no_valid_citations")
        return refusal()
    return AskResponse(answer=answer, citations=citations, refused=False)


class GuardedAnswerer:
    """Applies the question-level rules (4) before delegating to any ``Answerer``."""

    def __init__(self, inner: Answerer) -> None:
        self.inner = inner

    async def answer(self, question: str, fund_ids: list[str] | None = None) -> AskResponse:
        if is_personal_advice_request(question):
            logger.info("guardrail_refused", reason="personal_advice")
            return advice_refusal()
        return await self.inner.answer(question, fund_ids)
