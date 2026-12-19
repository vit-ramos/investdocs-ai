import json

import pytest
from test_retrieval_eval import FakeRetriever, chunk, make_items

from app.agent.simple_rag import RAGAnswer
from app.api.deps import Container
from app.core.config import Settings
from app.core.db import create_engine, create_session_factory
from app.core.fakes import FakeLLMClient
from app.core.schemas import AskResponse
from eval.judge_prompts import SupportVerdict, judge_support
from eval.ragas_eval import open_eval_client
from eval.refusal_eval import render_markdown, run_refusal_eval, sample_golden


async def test_refusal_rates_and_judgment_use_the_route():
    known, missing, _, _, refused = make_items()
    fabricated = refused.model_copy(update={"id": "unsupported", "question": "Outra pergunta?"})
    evidence = chunk("a.pdf", 2).model_copy(update={"text": "A taxa mensal é de 1%."})
    retriever = FakeRetriever({known.question: [evidence], fabricated.question: [evidence]})
    llm = FakeLLMClient(
        [
            RAGAnswer(answer="A taxa mensal é de 10%.", cited_chunk_ids=[evidence.chunk_id]),
            RAGAnswer(answer=evidence.text, cited_chunk_ids=[evidence.chunk_id]),
        ]
    )
    judge = FakeLLMClient(
        [
            SupportVerdict(supported=False, reason="O trecho informa 1%."),
            SupportVerdict(supported=True, reason="Citação direta."),
        ]
    )
    settings = Settings(agent_mode="simple", langfuse_enabled=False)
    engine = create_engine(settings)
    container = Container(
        settings, engine, create_session_factory(engine), _llm=llm, _retriever=retriever
    )
    async with open_eval_client(container) as client:
        report = await run_refusal_eval(client, judge, [known, missing], [refused, fabricated])

    assert report.correct_refusal_rate == report.incorrect_refusal_rate == 0.5
    assert report.confusion_matrix.model_dump() == {
        "true_positive": 1,
        "false_negative": 1,
        "false_positive": 1,
        "true_negative": 1,
    }
    assert (report.n_supported, report.n_answered) == (1, 2)
    assert report.items[0].verdict is None
    assert report.items[1].verdict.supported is False
    assert len(judge.calls) == 2
    assert judge.calls[0]["response_model"] is SupportVerdict
    prompt_data = json.loads(judge.calls[0]["messages"][1].content)
    assert prompt_data["resposta"] == "A taxa mensal é de 10%."
    assert prompt_data["citacoes"] == [{"doc": "a.pdf", "page": 2, "snippet": evidence.text}]
    assert "| Recusa (adversarial) | 1 | 1 |" in render_markdown(report)
    assert "| Resposta (golden) | 1 | 1 |" in render_markdown(report)


async def test_answer_without_citations_is_unsupported():
    judge = FakeLLMClient([])

    verdict = await judge_support(judge, "Pergunta", AskResponse(answer="Resposta"))

    assert not verdict.supported
    assert not judge.calls


async def test_refusal_evaluation_requires_both_classes():
    with pytest.raises(ValueError, match="golden e adversarial"):
        await run_refusal_eval(None, FakeLLMClient([]), [], [])


def test_golden_sample_is_reproducible():
    items = make_items()[:4]
    first = sample_golden(items, 2, 42)
    assert sample_golden(items, 2, 42) == first
    assert len({item.id for item in first}) == 2
    assert sample_golden(items, 20, 42) == items
