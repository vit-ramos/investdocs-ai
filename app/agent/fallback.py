"""Automatic fallback from the tool-calling agent to simple RAG.

Free models (OpenRouter/Gemini) may reject ``tools``. When that happens we log a warning and
answer with ``SimpleRAG`` (a single LLM call, no tools) from then on.
"""

from app.agent.base import Answerer
from app.core.llm_openai import ToolsNotSupportedError
from app.core.logging import get_logger
from app.core.schemas import AskResponse

logger = get_logger(__name__)


class ToolFallbackAnswerer:
    def __init__(self, primary: Answerer, fallback: Answerer) -> None:
        self._primary = primary
        self._fallback = fallback
        self._degraded = False

    async def answer(self, question: str, fund_ids: list[str] | None = None) -> AskResponse:
        if not self._degraded:
            try:
                return await self._primary.answer(question, fund_ids)
            except ToolsNotSupportedError:
                self._degraded = True
                logger.warning("agent_mode_fallback_simple", reason="tools_not_supported")
        return await self._fallback.answer(question, fund_ids)
