"""Evaluate the in-process /ask route with optional Ragas metrics."""

import argparse
import asyncio
import math
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Literal

from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from app.api.deps import Container
from app.api.main import create_app
from app.core.config import Settings, get_settings
from app.core.db import create_engine, create_session_factory
from app.core.interfaces import EmbeddingClient, LLMClient, Message
from app.core.schemas import AskRequest, AskResponse, GoldenItem, RetrievedChunk
from app.retrieval.base import Retriever
from app.retrieval.vector import VectorRetriever
from eval.report import (
    RESULTS_DIR,
    RagasItemResult,
    RagasReport,
    config_name,
    summarize_ragas,
    write_report,
)
from eval.retrieval_eval import load_golden
from eval.validate_dataset import GOLDEN_PATH

Pipeline = Literal["vector", "api"]
ContextBatches = list[list[RetrievedChunk]]
Score = Callable[[str, str, str, list[str]], Awaitable[dict[str, float | None]]]


class RecordingRetriever:
    """Record the ranked batches returned during a single /ask request."""

    def __init__(self, inner: Retriever) -> None:
        self.inner = inner
        self.batches: ContextVar[ContextBatches | None] = ContextVar(
            "retrieval_batches", default=None
        )

    async def search(
        self, query: str, k: int, fund_ids: list[str] | None = None
    ) -> list[RetrievedChunk]:
        batches = self.batches.get()
        batch: list[RetrievedChunk] = []
        if batches is not None:
            batches.append(batch)
        chunks = await self.inner.search(query, k, fund_ids)
        batch.extend(chunks)
        return chunks


class RagasContainer(Container):
    """Wire the normal answerer with an instrumented retriever."""

    def __init__(self, settings: Settings, pipeline: Pipeline) -> None:
        if pipeline == "vector":
            settings = settings.model_copy(update={"agent_mode": "simple", "reranker": "none"})
        engine = create_engine(settings)
        super().__init__(settings, engine, create_session_factory(engine))
        self.pipeline = pipeline
        self._recording_retriever: RecordingRetriever | None = None

    def retriever(self) -> RecordingRetriever:
        if self._recording_retriever is None:
            inner = (
                VectorRetriever(self.session_factory, self.embedder())
                if self.pipeline == "vector"
                else super().retriever()
            )
            self._recording_retriever = RecordingRetriever(inner)
        return self._recording_retriever


@asynccontextmanager
async def open_eval_client(container: Container) -> AsyncIterator[AsyncClient]:
    """Run the real ASGI route locally with the supplied container."""
    try:
        async with AsyncClient(
            transport=ASGITransport(app=create_app(container=container)),
            base_url="http://eval",
        ) as client:
            yield client
    finally:
        try:
            container.tracer().shutdown()
        finally:
            await container.engine.dispose()


async def ask_item(client: AsyncClient, item: GoldenItem) -> AskResponse:
    """Send the item's question without using reference annotations as query filters."""
    request = AskRequest(question=item.question)
    response = await client.post("/ask", json=request.model_dump(mode="json"))
    response.raise_for_status()
    return AskResponse.model_validate(response.json())


def positive_int(value: str) -> int:
    result = int(value)
    if result < 1:
        raise argparse.ArgumentTypeError("Informe um inteiro maior que zero.")
    return result


def _ragas_components():
    try:
        from ragas.embeddings.base import BaseRagasEmbedding
        from ragas.llms.base import InstructorBaseRagasLLM
        from ragas.metrics.collections import AnswerRelevancy, ContextPrecision, Faithfulness
    except ModuleNotFoundError as exc:
        if exc.name != "ragas":
            raise
        raise RuntimeError("Ragas indisponível. Execute com `uv run --extra eval`.") from exc
    return (
        BaseRagasEmbedding,
        InstructorBaseRagasLLM,
        AnswerRelevancy,
        ContextPrecision,
        Faithfulness,
    )


def build_scorer(llm: LLMClient, embedder: EmbeddingClient) -> Score:
    """Configure Ragas with adapters for the application's provider interfaces."""
    embedding_base, llm_base, relevancy_cls, precision_cls, faithfulness_cls = _ragas_components()

    class RagasLLM(llm_base):
        def generate[T: BaseModel](self, prompt: str, response_model: type[T]) -> T:
            return asyncio.run(self.agenerate(prompt, response_model))

        async def agenerate[T: BaseModel](self, prompt: str, response_model: type[T]) -> T:
            result = await llm.complete(
                [Message(role="user", content=prompt)], response_model=response_model
            )
            if isinstance(result.parsed, response_model):
                return result.parsed
            if result.content:
                return response_model.model_validate_json(result.content)
            raise ValueError("O avaliador Ragas recebeu uma resposta sem conteúdo.")

    class RagasEmbedding(embedding_base):
        def embed_text(self, text: str, **kwargs) -> list[float]:
            return asyncio.run(self.aembed_text(text))

        async def aembed_text(self, text: str, **kwargs) -> list[float]:
            return (await self.aembed_texts([text]))[0]

        async def aembed_texts(self, texts: list[str], **kwargs) -> list[list[float]]:
            return await embedder.embed(texts)

    ragas_llm = RagasLLM()
    faithfulness = faithfulness_cls(llm=ragas_llm)
    relevancy = relevancy_cls(llm=ragas_llm, embeddings=RagasEmbedding())
    precision = precision_cls(llm=ragas_llm)

    async def score(
        question: str, answer: str, reference: str, contexts: list[str]
    ) -> dict[str, float | None]:
        faithfulness_score = None
        precision_score = 0.0
        if contexts:
            if answer:
                result = await faithfulness.ascore(
                    user_input=question, response=answer, retrieved_contexts=contexts
                )
                faithfulness_score = float(result.value)
            result = await precision.ascore(
                user_input=question, reference=reference, retrieved_contexts=contexts
            )
            precision_score = float(result.value)
        relevancy_score = (
            float((await relevancy.ascore(user_input=question, response=answer)).value)
            if answer
            else None
        )
        scores = {
            "faithfulness": faithfulness_score,
            "answer_relevancy": relevancy_score,
            "context_precision": precision_score,
        }
        return {
            name: score if score is not None and math.isfinite(score) else None
            for name, score in scores.items()
        }

    return score


async def run_ragas_eval(
    client: AsyncClient,
    recorder: RecordingRetriever,
    scorer: Score,
    items: Sequence[GoldenItem],
    *,
    config: str,
    dataset: str,
    pipeline: Pipeline,
) -> RagasReport:
    results = []
    for item in items:
        batches: ContextBatches = []
        token = recorder.batches.set(batches)
        try:
            response = await ask_item(client, item)
        finally:
            recorder.batches.reset(token)
        contexts: dict[str, str] = {}
        for batch in batches:
            for chunk in batch:
                contexts.setdefault(chunk.chunk_id, chunk.text)
        # Refusals have no claims to score, but their retrieval can still be measured.
        scores = await scorer(
            item.question,
            "" if response.refused else response.answer,
            item.expected_answer,
            list(contexts.values()),
        )
        results.append(
            RagasItemResult(id=item.id, kind=item.kind, refused=response.refused, scores=scores)
        )
    return summarize_ragas(results, config=config, dataset=dataset, pipeline=pipeline)


async def _run(args: argparse.Namespace) -> RagasReport:
    _ragas_components()
    items = [item for item in load_golden(args.dataset) if item.kind != "adversarial"]
    items = items[: args.subset]
    if not items:
        raise ValueError("O conjunto precisa incluir itens factuais, comparativos ou de cálculo.")
    container = RagasContainer(get_settings(), args.pipeline)
    async with open_eval_client(container) as client:
        return await run_ragas_eval(
            client,
            container.retriever(),
            build_scorer(container.llm(), container.embedder()),
            items,
            config=args.config,
            dataset=str(args.dataset),
            pipeline=args.pipeline,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Avalia o /ask com Ragas.")
    parser.add_argument("--subset", type=positive_int, metavar="N")
    parser.add_argument("--config", metavar="NOME")
    parser.add_argument("--dataset", type=Path, default=GOLDEN_PATH)
    parser.add_argument("--pipeline", choices=("vector", "api"), default="vector")
    parser.add_argument("--out-dir", type=Path, default=RESULTS_DIR)
    args = parser.parse_args()
    if args.config is None:
        args.config = "vector-baseline" if args.pipeline == "vector" else "api"
    try:
        config_name(args.config)
        report = asyncio.run(_run(args))
        markdown, latest = write_report(report, args.out_dir)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"Falha na avaliação ({exc})\n")
    print(f"Relatórios gravados em {markdown} e {latest}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
