import pytest

from app.agent.guardrails import (
    GuardedAnswerer,
    finalize_answer,
    has_enough_evidence,
    is_personal_advice_request,
)
from app.agent.prompts import ADVICE_REFUSAL_MESSAGE, REFUSAL_MESSAGE
from app.agent.simple_rag import RAGAnswer, SimpleRAG
from app.agent.state import AgentAnswer
from app.core.fakes import FakeLLMClient
from app.core.interfaces import LLMResult, ToolCall
from app.core.schemas import AskResponse, RetrievedChunk


def chunk(cid: str, score: float = 0.5) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=cid,
        doc_id="d",
        page_number=4,
        chunk_index=0,
        text="O fundo cobra taxa de performance de 20% sobre o que exceder o CDI.",
        token_count=12,
        score=score,
        retriever="hybrid",
        filename="fundo_regulamento.pdf",
        fund_id="fundo",
    )


class FakeRetriever:
    def __init__(self, chunks):
        self.chunks = chunks

    async def search(self, query, k, fund_ids=None):
        return self.chunks[:k]


# Rule 1 and 2 -------------------------------------------------------------------------


def test_invalid_ids_are_dropped_and_valid_kept():
    resp = finalize_answer("20%.", ["x", "c1", "y"], False, [chunk("c1")])
    assert not resp.refused and len(resp.citations) == 1
    assert resp.citations[0].doc == "fundo_regulamento.pdf" and resp.citations[0].page == 4


def test_answer_without_valid_citation_is_refused():
    for cited in ([], ["inexistente"]):
        resp = finalize_answer("Resposta sem fonte.", cited, False, [chunk("c1")])
        assert resp == AskResponse(answer=REFUSAL_MESSAGE, citations=[], refused=True)


def test_model_refusal_and_unparsed_output_use_standard_message():
    assert finalize_answer("não sei", ["c1"], True, [chunk("c1")]).answer == REFUSAL_MESSAGE
    assert finalize_answer(None, [], False, [chunk("c1")]).answer == REFUSAL_MESSAGE


# Rule 3 --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("scores", "minimum", "expected"),
    [([], 0.0, False), ([0.1], 0.0, True), ([0.1, 0.4], 0.3, True), ([0.1, 0.2], 0.3, False)],
)
def test_has_enough_evidence(scores, minimum, expected):
    chunks = [chunk(f"c{i}", s) for i, s in enumerate(scores)]
    assert has_enough_evidence(chunks, minimum) is expected


async def test_simple_rag_refuses_low_evidence_without_llm_call():
    llm = FakeLLMClient([])
    rag = SimpleRAG(FakeRetriever([chunk("c1", 0.1)]), llm, min_evidence_score=0.5)
    assert (await rag.answer("taxa de performance?")).refused
    assert llm.calls == []


async def test_agent_refuses_low_evidence_without_answer_call():
    from app.agent.graph import GraphAgent

    llm = FakeLLMClient(
        [
            LLMResult(tool_calls=[ToolCall(id="1", name="search_docs", arguments={"query": "x"})]),
            LLMResult(content="rascunho"),
            AgentAnswer(answer="não deveria ser usada", cited_chunk_ids=["c1"]),
        ]
    )
    agent = GraphAgent(FakeRetriever([chunk("c1", 0.1)]), llm, min_evidence_score=0.5)
    resp = await agent.answer("taxa?")
    assert resp.refused and len(llm.calls) == 2  # the structured answer call was skipped


# Rule 4 --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "question",
    [
        "Devo investir no Verde?",
        "Eu deveria resgatar meu dinheiro do KNCR11 agora?",
        "Vale a pena aplicar no Trend DI?",
        "Qual é o melhor fundo para mim?",
        "Você recomenda o HGLG11?",
        "Me recomenda um fundo de crédito privado",
        "Onde devo investir 10 mil reais?",
        "O Capitânia Premium é um bom investimento?",
        "VOCÊ ME INDICA algum desses fundos?",
        "Em qual fundo devo colocar minha reserva?",
    ],
)
def test_personal_advice_is_detected(question):
    assert is_personal_advice_request(question)


@pytest.mark.parametrize(
    "question",
    [
        "Qual a taxa de administração do Trend DI?",
        "O regulamento recomenda algum prazo mínimo de investimento?",
        "Qual o público-alvo do fundo Verde?",
        "Qual o prazo de resgate do Itaú Privilege DI?",
        "Quanto rendeu o KNCR11 em outubro de 2026?",
        "Compare a taxa de performance do Verde e do Dynamo Cougar.",
        "Qual a melhor rentabilidade mensal divulgada na lâmina?",
    ],
)
def test_factual_questions_are_not_advice(question):
    assert not is_personal_advice_request(question)


async def test_guarded_answerer_blocks_advice_before_inner():
    class Inner:
        calls = 0

        async def answer(self, question, fund_ids=None):
            Inner.calls += 1
            return AskResponse(answer="ok", citations=[], refused=False)

    guarded = GuardedAnswerer(Inner())
    resp = await guarded.answer("Devo investir no Verde?")
    assert resp.refused and resp.answer == ADVICE_REFUSAL_MESSAGE and Inner.calls == 0
    assert (await guarded.answer("Qual a taxa?")).answer == "ok" and Inner.calls == 1


async def test_simple_rag_still_answers_with_default_threshold():
    llm = FakeLLMClient([RAGAnswer(answer="20%.", cited_chunk_ids=["c1"])])
    resp = await SimpleRAG(FakeRetriever([chunk("c1", 0.01)]), llm).answer("performance?")
    assert not resp.refused
