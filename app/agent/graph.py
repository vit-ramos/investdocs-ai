"""Tool-calling agent built as a LangGraph state graph.

Graph::

    START -> act --(tool calls, steps < max)--> tools -> act
                 --(tool calls, steps == max)--> limit -> END   (refusal)
                 --(no tool calls)-------------> answer -> END

Every LLM call goes through our ``LLMClient`` interface (no LangChain chat models), so the
graph runs against ``FakeLLMClient`` in tests. Citations are built only from chunks that
tools actually returned during the run (accumulated in ``AgentState.chunks``).
"""

from typing import Any, Literal

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel

from app.agent.prompts import (
    AGENT_ANSWER_SYSTEM_PROMPT,
    AGENT_SYSTEM_PROMPT,
    build_agent_answer_prompt,
    build_agent_user_prompt,
    format_agent_chunks,
)
from app.agent.simple_rag import build_citations, refusal
from app.agent.state import AgentAnswer, AgentState, initial_state
from app.agent.tools import (
    TOOL_SPECS,
    CalcOutput,
    CompareFundsOutput,
    SearchDocsOutput,
    ToolError,
    execute_tool,
)
from app.core import tracing
from app.core.interfaces import LLMClient, Message, ToolCall
from app.core.logging import get_logger
from app.core.schemas import AskResponse, RetrievedChunk
from app.retrieval.base import Retriever

logger = get_logger(__name__)

DEFAULT_MAX_STEPS = 5


def render_tool_output(output: BaseModel) -> tuple[str, list[RetrievedChunk]]:
    """Compact text shown to the LLM for a tool result, plus the chunks it carries."""
    if isinstance(output, SearchDocsOutput):
        if not output.chunks:
            return "Nenhum trecho encontrado.", []
        return f"Trechos encontrados:\n\n{format_agent_chunks(output.chunks)}", output.chunks
    if isinstance(output, CompareFundsOutput):
        sections: list[str] = []
        chunks: list[RetrievedChunk] = []
        for fund_id, fund_chunks in output.by_fund.items():
            body = format_agent_chunks(fund_chunks) if fund_chunks else "Nenhum trecho encontrado."
            sections.append(f"## Fundo {fund_id}\n\n{body}")
            chunks.extend(fund_chunks)
        return "\n\n".join(sections), chunks
    if isinstance(output, CalcOutput):
        return f"Resultado: {output.result}\n{output.explanation}", []
    return output.model_dump_json(), []


class GraphAgent:
    """``Answerer`` that lets the LLM call tools in a loop, then writes a cited answer."""

    def __init__(
        self, retriever: Retriever, llm: LLMClient, max_steps: int = DEFAULT_MAX_STEPS
    ) -> None:
        if max_steps < 1:
            raise ValueError("max_steps must be >= 1")
        self._retriever = retriever
        self._llm = llm
        self._max_steps = max_steps
        self._graph = self._build()

    # --- nodes ---------------------------------------------------------------------------

    async def _act(self, state: AgentState) -> dict[str, Any]:
        result = await self._llm.complete(state["messages"], tools=TOOL_SPECS)
        assistant = Message(
            role="assistant", content=result.content, tool_calls=result.tool_calls or None
        )
        return {"messages": [*state["messages"], assistant], "steps": state["steps"] + 1}

    def _route(self, state: AgentState) -> Literal["tools", "answer", "limit"]:
        last = state["messages"][-1]
        if not last.tool_calls:
            return "answer"
        if state["steps"] >= self._max_steps:
            return "limit"
        return "tools"

    async def _run_tool(self, call: ToolCall, fund_ids: list[str] | None) -> BaseModel:
        arguments = dict(call.arguments)
        # Keep the user's fund filter when the LLM searches without one.
        if call.name == "search_docs" and fund_ids and not arguments.get("fund_ids"):
            arguments["fund_ids"] = fund_ids
        with tracing.span(f"tool:{call.name}", kind="tool", input=arguments) as sp:
            output = await execute_tool(call.name, arguments, self._retriever)
            sp.update(output=output.model_dump(mode="json"))
        return output

    async def _tools(self, state: AgentState) -> dict[str, Any]:
        messages = list(state["messages"])
        chunks = dict(state["chunks"])
        calc_results = list(state["calc_results"])
        for call in messages[-1].tool_calls or []:
            try:
                output = await self._run_tool(call, state["fund_ids"])
            except ToolError as err:
                logger.info("agent_tool_error", tool=call.name, error=str(err))
                content = f"Erro: {err}"
            else:
                content, found = render_tool_output(output)
                for chunk in found:
                    chunks.setdefault(chunk.chunk_id, chunk)
                if isinstance(output, CalcOutput):
                    calc_results.append(output.explanation)
            messages.append(Message(role="tool", tool_call_id=call.id, content=content))
        return {"messages": messages, "chunks": chunks, "calc_results": calc_results}

    async def _answer(self, state: AgentState) -> dict[str, Any]:
        chunks = list(state["chunks"].values())
        if not chunks:
            logger.info("agent_refused", reason="no_chunks")
            return {"final": refusal()}

        result = await self._llm.complete(
            [
                Message(role="system", content=AGENT_ANSWER_SYSTEM_PROMPT),
                Message(
                    role="user",
                    content=build_agent_answer_prompt(
                        state["question"],
                        chunks,
                        state["calc_results"],
                        state["messages"][-1].content,
                    ),
                ),
            ],
            response_model=AgentAnswer,
        )
        parsed = result.parsed
        if not isinstance(parsed, AgentAnswer):
            logger.warning("agent_refused", reason="unparsed_output")
            return {"final": refusal()}
        if parsed.refused:
            logger.info("agent_refused", reason="llm")
            return {"final": refusal()}
        citations = build_citations(parsed.cited_chunk_ids, chunks)
        if not citations:
            logger.info("agent_refused", reason="no_valid_citations", cited=parsed.cited_chunk_ids)
            return {"final": refusal()}
        return {"final": AskResponse(answer=parsed.answer, citations=citations, refused=False)}

    async def _limit(self, state: AgentState) -> dict[str, Any]:
        logger.info("agent_refused", reason="max_steps", steps=state["steps"])
        return {"final": refusal()}

    # --- wiring --------------------------------------------------------------------------

    def _build(self) -> CompiledStateGraph:
        graph = StateGraph(AgentState)
        graph.add_node("act", self._act)
        graph.add_node("tools", self._tools)
        graph.add_node("answer", self._answer)
        graph.add_node("limit", self._limit)
        graph.add_edge(START, "act")
        graph.add_conditional_edges(
            "act", self._route, {"tools": "tools", "answer": "answer", "limit": "limit"}
        )
        graph.add_edge("tools", "act")
        graph.add_edge("answer", END)
        graph.add_edge("limit", END)
        return graph.compile()

    async def answer(self, question: str, fund_ids: list[str] | None = None) -> AskResponse:
        messages = [
            Message(role="system", content=AGENT_SYSTEM_PROMPT),
            Message(role="user", content=build_agent_user_prompt(question, fund_ids)),
        ]
        # Each iteration is two supersteps (act + tools), plus the final node.
        config = {"recursion_limit": 2 * self._max_steps + 5}
        state = await self._graph.ainvoke(initial_state(question, fund_ids, messages), config)
        final = state.get("final")
        return final if isinstance(final, AskResponse) else refusal()
