import builtins
import json

import pytest
from test_retrieval_eval import FakeRetriever, chunk, make_items

from app.agent.simple_rag import RAGAnswer
from app.core.config import Settings
from app.core.fakes import FakeEmbeddingClient, FakeLLMClient
from eval.ragas_eval import RagasContainer, RecordingRetriever, build_scorer, open_eval_client
from eval.ragas_eval import run_ragas_eval as evaluate
from eval.report import write_report


async def test_ragas_uses_route_and_actual_retrieved_chunks(tmp_path):
    item, empty = make_items()[:2]
    first = chunk("a.pdf", 2).model_copy(update={"text": "Trecho citado"})
    second = chunk("other.pdf", 3).model_copy(update={"text": "Trecho recuperado sem citação"})
    fake_retriever = FakeRetriever({item.question: [first, second]})
    llm = FakeLLMClient([RAGAnswer(answer="Resposta da rota", cited_chunk_ids=[first.chunk_id])])
    container = RagasContainer(Settings(langfuse_enabled=False), "vector")
    container._llm = llm
    recorder = RecordingRetriever(fake_retriever)
    container._recording_retriever = recorder
    calls = []

    async def score(question, answer, reference, contexts):
        calls.append((question, answer, reference, contexts))
        if not contexts:
            return {"faithfulness": None, "answer_relevancy": None, "context_precision": 0.0}
        return {"faithfulness": 0.9, "answer_relevancy": 0.8, "context_precision": 0.7}

    async with open_eval_client(container) as client:
        report = await evaluate(
            client,
            recorder,
            score,
            [item, empty],
            config="test",
            dataset="test.jsonl",
            pipeline="vector",
        )

    assert container.settings.agent_mode == "simple"
    assert calls == [
        (item.question, "Resposta da rota", item.expected_answer, [first.text, second.text]),
        (empty.question, "", empty.expected_answer, []),
    ]
    assert all(call["fund_ids"] is None for call in fake_retriever.calls)
    assert [item.refused for item in report.items] == [False, True]
    assert report.metrics["faithfulness"].n_scored == 1
    assert report.metrics["context_precision"].mean == pytest.approx(0.35)
    markdown, latest = write_report(report, tmp_path)
    assert markdown.name.endswith("_test.md")
    assert "| faithfulness | 0.9000 | 1 |" in markdown.read_text(encoding="utf-8")
    assert json.loads(latest.read_text(encoding="utf-8")) == report.model_dump(mode="json")


def test_missing_ragas_suggests_installing_the_extra(monkeypatch):
    real_import = builtins.__import__

    def without_ragas(name, *args, **kwargs):
        if name.startswith("ragas."):
            raise ModuleNotFoundError(name="ragas")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_ragas)
    with pytest.raises(RuntimeError, match="uv run --extra eval"):
        build_scorer(FakeLLMClient([]), FakeEmbeddingClient())


async def test_optional_ragas_metrics_use_provider_fakes(monkeypatch):
    monkeypatch.setenv("RAGAS_DO_NOT_TRACK", "true")
    pytest.importorskip("ragas")
    fact = "A taxa é de 1% ao ano."
    question = "Qual é a taxa?"
    llm = FakeLLMClient(
        [
            json.dumps({"statements": [fact]}),
            json.dumps({"statements": [{"statement": fact, "reason": "evidência", "verdict": 1}]}),
            json.dumps({"reason": "relevante", "verdict": 1}),
            *[json.dumps({"question": question, "noncommittal": 0})] * 3,
        ]
    )
    embedder = FakeEmbeddingClient(dim=8)
    scorer = build_scorer(llm, embedder)

    result = await scorer(question, fact, fact, [fact])

    assert result == pytest.approx(
        {"faithfulness": 1.0, "answer_relevancy": 1.0, "context_precision": 1.0}
    )
    assert len(llm.calls) == 6
    assert embedder.batches == [[question], [question, question, question]]
