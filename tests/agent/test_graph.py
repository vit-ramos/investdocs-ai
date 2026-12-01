import pytest

from app.agent.base import Answerer
from app.agent.graph import GraphAgent, render_tool_output
from app.agent.prompts import REFUSAL_MESSAGE
from app.agent.state import AgentAnswer
from app.agent.tools import TOOL_SPECS, SearchDocsOutput
from app.core.fakes import FakeLLMClient
from app.core.interfaces import LLMResult, ToolCall
from app.core.schemas import RetrievedChunk


def chunk(cid: str, fund: str = "fundo_a", text: str = "Taxa de administração: 0,5% a.a.", page=2):
    return RetrievedChunk(
        chunk_id=cid,
        doc_id=f"doc_{fund}",
        page_number=page,
        chunk_index=0,
        text=text,
        token_count=10,
        score=0.9,
        retriever="hybrid",
        filename=f"{fund}_lamina.pdf",
        fund_id=fund,
    )


class FakeRetriever:
    """Returns the chunks of the requested funds (all chunks when unfiltered)."""

    def __init__(self, chunks):
        self.chunks = chunks
        self.calls = []

    async def search(self, query, k, fund_ids=None):
        self.calls.append((query, k, fund_ids))
        found = [c for c in self.chunks if fund_ids is None or c.fund_id in fund_ids]
        return found[:k]


def tool_call(name: str, call_id: str = "call_1", **arguments) -> LLMResult:
    return LLMResult(tool_calls=[ToolCall(id=call_id, name=name, arguments=arguments)])


def final(text: str = "Rascunho.") -> LLMResult:
    return LLMResult(content=text)


def tool_messages(llm: FakeLLMClient, call_index: int):
    return [m for m in llm.calls[call_index]["messages"] if m.role == "tool"]


def test_graph_agent_is_an_answerer():
    assert isinstance(GraphAgent(FakeRetriever([]), FakeLLMClient([])), Answerer)


def test_max_steps_must_be_positive():
    with pytest.raises(ValueError):
        GraphAgent(FakeRetriever([]), FakeLLMClient([]), max_steps=0)


async def test_single_tool_call_gives_grounded_answer():
    retriever = FakeRetriever([chunk("c1"), chunk("c2", text="Outro trecho.", page=5)])
    llm = FakeLLMClient(
        [
            tool_call("search_docs", query="taxa de administração"),
            final("A taxa é 0,5% a.a."),
            AgentAnswer(answer="A taxa de administração é 0,5% a.a.", cited_chunk_ids=["c1"]),
        ]
    )

    resp = await GraphAgent(retriever, llm).answer("Qual a taxa de administração?", ["fundo_a"])

    assert not resp.refused
    assert resp.answer == "A taxa de administração é 0,5% a.a."
    assert [(c.doc, c.page) for c in resp.citations] == [("fundo_a_lamina.pdf", 2)]
    # User fund filter is applied when the LLM searches without one.
    assert retriever.calls == [("taxa de administração", 8, ["fundo_a"])]
    # act calls get the tools; the tool result shows ids, document and page.
    assert llm.calls[0]["tools"] == TOOL_SPECS
    assert llm.calls[1]["tools"] == TOOL_SPECS
    [tool_msg] = tool_messages(llm, 1)
    assert tool_msg.tool_call_id == "call_1"
    assert "id: c1" in tool_msg.content and "documento: fundo_a_lamina.pdf" in tool_msg.content
    assert "página: 5" in tool_msg.content
    assistant = llm.calls[1]["messages"][-2]
    assert assistant.role == "assistant" and assistant.tool_calls[0].name == "search_docs"
    # Final call: structured output, with the collected chunks and the draft.
    last = llm.calls[2]
    assert last["response_model"] is AgentAnswer and last["tools"] is None
    assert "id: c2" in last["messages"][1].content
    assert "A taxa é 0,5% a.a." in last["messages"][1].content


async def test_compare_two_funds_cites_both():
    retriever = FakeRetriever(
        [chunk("a1", fund="fundo_a"), chunk("b1", fund="fundo_b", text="Taxa: 1,0% a.a.")]
    )
    llm = FakeLLMClient(
        [
            tool_call(
                "compare_funds", fund_ids=["fundo_a", "fundo_b"], aspect="taxa de administração"
            ),
            final(),
            AgentAnswer(answer="A cobra 0,5%; B cobra 1,0%.", cited_chunk_ids=["a1", "b1"]),
        ]
    )

    resp = await GraphAgent(retriever, llm).answer("Compare as taxas de A e B")

    assert not resp.refused
    assert {c.doc for c in resp.citations} == {"fundo_a_lamina.pdf", "fundo_b_lamina.pdf"}
    assert sorted(call[2] for call in retriever.calls) == [["fundo_a"], ["fundo_b"]]
    [tool_msg] = tool_messages(llm, 1)
    assert "## Fundo fundo_a" in tool_msg.content and "## Fundo fundo_b" in tool_msg.content


async def test_step_limit_refuses():
    retriever = FakeRetriever([chunk("c1")])
    llm = FakeLLMClient(
        [tool_call("search_docs", call_id=f"call_{i}", query=f"q{i}") for i in range(3)]
    )

    resp = await GraphAgent(retriever, llm, max_steps=3).answer("Pergunta difícil")

    assert resp.refused and resp.answer == REFUSAL_MESSAGE and resp.citations == []
    assert len(llm.calls) == 3
    # The tool calls of the last iteration are not executed.
    assert len(retriever.calls) == 2


async def test_default_step_limit_is_five():
    llm = FakeLLMClient(
        [tool_call("search_docs", call_id=f"call_{i}", query="q") for i in range(5)]
    )
    resp = await GraphAgent(FakeRetriever([chunk("c1")]), llm).answer("q")
    assert resp.refused
    assert len(llm.calls) == 5


async def test_citing_unknown_chunk_refuses():
    llm = FakeLLMClient(
        [
            tool_call("search_docs", query="taxa"),
            final(),
            AgentAnswer(answer="Inventado.", cited_chunk_ids=["nao_existe"]),
        ]
    )
    resp = await GraphAgent(FakeRetriever([chunk("c1")]), llm).answer("q")
    assert resp.refused and resp.answer == REFUSAL_MESSAGE and resp.citations == []


async def test_unknown_ids_are_dropped_from_valid_answer():
    llm = FakeLLMClient(
        [
            tool_call("search_docs", query="taxa"),
            final(),
            AgentAnswer(answer="0,5% a.a.", cited_chunk_ids=["fake", "c1"]),
        ]
    )
    resp = await GraphAgent(FakeRetriever([chunk("c1")]), llm).answer("q")
    assert not resp.refused
    assert [c.doc for c in resp.citations] == ["fundo_a_lamina.pdf"]


async def test_llm_refusal_is_standard_refusal():
    llm = FakeLLMClient(
        [
            tool_call("search_docs", query="x"),
            final(),
            AgentAnswer(answer="Não sei.", cited_chunk_ids=["c1"], refused=True),
        ]
    )
    resp = await GraphAgent(FakeRetriever([chunk("c1")]), llm).answer("q")
    assert resp.refused and resp.answer == REFUSAL_MESSAGE and resp.citations == []


async def test_answer_without_any_tool_call_refuses_without_answer_call():
    llm = FakeLLMClient([final("Sei de cabeça.")])
    resp = await GraphAgent(FakeRetriever([chunk("c1")]), llm).answer("q")
    assert resp.refused and resp.answer == REFUSAL_MESSAGE
    assert len(llm.calls) == 1


async def test_empty_search_refuses():
    llm = FakeLLMClient([tool_call("search_docs", query="x"), final()])
    resp = await GraphAgent(FakeRetriever([]), llm).answer("q")
    assert resp.refused
    [tool_msg] = tool_messages(llm, 1)
    assert tool_msg.content == "Nenhum trecho encontrado."


async def test_tool_error_is_fed_back_and_agent_recovers():
    retriever = FakeRetriever([chunk("c1")])
    llm = FakeLLMClient(
        [
            tool_call("search_docs", call_id="bad", k=99),  # missing query, k out of range
            tool_call("search_docs", call_id="good", query="taxa"),
            final(),
            AgentAnswer(answer="0,5% a.a.", cited_chunk_ids=["c1"]),
        ]
    )

    resp = await GraphAgent(retriever, llm).answer("q")

    assert not resp.refused
    [error_msg] = tool_messages(llm, 1)
    assert error_msg.tool_call_id == "bad"
    assert error_msg.content.startswith("Erro: Invalid arguments for tool 'search_docs'")
    assert len(retriever.calls) == 1


async def test_unknown_tool_is_fed_back():
    llm = FakeLLMClient([tool_call("delete_everything"), final("Desisto.")])
    resp = await GraphAgent(FakeRetriever([chunk("c1")]), llm).answer("q")
    assert resp.refused
    [error_msg] = tool_messages(llm, 1)
    assert "Unknown tool 'delete_everything'" in error_msg.content


async def test_calc_path_uses_document_numbers():
    retriever = FakeRetriever([chunk("c1", text="Taxa de administração: 2% a.a.")])
    llm = FakeLLMClient(
        [
            tool_call("search_docs", query="taxa de administração"),
            tool_call(
                "calc",
                call_id="call_2",
                operation="net_return_after_admin_fee",
                gross_return=0.10,
                admin_fee_annual=0.02,
            ),
            final("Rentabilidade líquida de 7,8%."),
            AgentAnswer(answer="Cerca de 7,8% líquidos ao ano.", cited_chunk_ids=["c1"]),
        ]
    )

    resp = await GraphAgent(retriever, llm).answer("Quanto rende líquido se render 10% bruto?")

    assert not resp.refused
    assert [c.page for c in resp.citations] == [2]
    calc_msg = tool_messages(llm, 2)[-1]
    assert calc_msg.tool_call_id == "call_2"
    assert calc_msg.content.startswith("Resultado: 0.078")
    assert "Resultados de cálculos" in llm.calls[3]["messages"][1].content


async def test_calc_only_without_documents_refuses():
    llm = FakeLLMClient([tool_call("calc", operation="expression", expression="1+1"), final("2")])
    resp = await GraphAgent(FakeRetriever([]), llm).answer("Quanto é 1+1?")
    assert resp.refused
    assert len(llm.calls) == 2


async def test_multiple_tool_calls_in_one_turn_accumulate_chunks():
    retriever = FakeRetriever([chunk("a1", fund="fundo_a"), chunk("b1", fund="fundo_b")])
    llm = FakeLLMClient(
        [
            LLMResult(
                tool_calls=[
                    ToolCall(
                        id="x",
                        name="search_docs",
                        arguments={"query": "a", "fund_ids": ["fundo_a"]},
                    ),
                    ToolCall(
                        id="y",
                        name="search_docs",
                        arguments={"query": "b", "fund_ids": ["fundo_b"]},
                    ),
                ]
            ),
            final(),
            AgentAnswer(answer="ok", cited_chunk_ids=["b1", "a1"]),
        ]
    )
    resp = await GraphAgent(retriever, llm).answer("q")
    assert [c.doc for c in resp.citations] == ["fundo_b_lamina.pdf", "fundo_a_lamina.pdf"]
    assert [m.tool_call_id for m in tool_messages(llm, 1)] == ["x", "y"]


def test_render_search_output_lists_chunk_metadata():
    text, chunks = render_tool_output(SearchDocsOutput(chunks=[chunk("c9", page=7)]))
    assert "id: c9 | fundo: fundo_a | documento: fundo_a_lamina.pdf | página: 7" in text
    assert [c.chunk_id for c in chunks] == ["c9"]


async def test_tool_calls_are_traced():
    from app.core.tracing import Tracer
    from tests.core.test_tracing import FakeBackend

    backend = FakeBackend()
    llm = FakeLLMClient(
        [
            tool_call("search_docs", query="taxa"),
            final(),
            AgentAnswer(answer="0,5% a.a.", cited_chunk_ids=["c1"]),
        ]
    )
    with Tracer(backend).start_trace("ask"):
        await GraphAgent(FakeRetriever([chunk("c1")]), llm).answer("taxa?")
    (root,) = backend.roots
    (tool,) = [n for n in root.children if n.kind == "tool"]
    assert tool.name == "tool:search_docs" and tool.input["query"] == "taxa"
    assert tool.fields["output"]["chunks"][0]["chunk_id"] == "c1"
