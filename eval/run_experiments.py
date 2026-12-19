"""Compare retrieval configurations on the same set of reference questions."""

import argparse
import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from app.agent.guardrails import is_personal_advice_request
from app.agent.simple_rag import RAGAnswer
from app.api.deps import Container
from app.core.config import Settings, get_settings
from app.core.db import create_engine, create_session_factory
from app.core.fakes import FakeLLMClient
from app.core.schemas import GoldenItem, RetrievedChunk
from app.retrieval.base import Retriever
from app.retrieval.factory import RetrievalMode, build_retriever
from eval.ragas_eval import (
    RecordingRetriever,
    build_scorer,
    open_eval_client,
    positive_int,
    run_ragas_eval,
)
from eval.report import RESULTS_DIR, write_text
from eval.retrieval_eval import load_golden, run_retrieval_eval
from eval.validate_dataset import GOLDEN_PATH

EXPERIMENTS_PATH = Path(__file__).with_name("experiments.yaml")
EXAMPLE_PATH = GOLDEN_PATH.with_name("golden.example.jsonl")


class Experiment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.+-]*$")
    retrieval: RetrievalMode
    reranker: Literal["none", "bge", "cohere"]


class ExperimentMatrix(BaseModel):
    model_config = ConfigDict(extra="forbid")

    experiments: list[Experiment]


@dataclass
class ExperimentResult:
    experiment: Experiment
    hit_at_5: float
    source_recall_at_5: float
    mrr: float
    faithfulness: float | None


@dataclass
class _FakeRetriever:
    chunks: dict[str, list[RetrievedChunk]]

    async def search(
        self, query: str, k: int, fund_ids: list[str] | None = None
    ) -> list[RetrievedChunk]:
        chunks = self.chunks.get(query, [])
        return [chunk for chunk in chunks if not fund_ids or chunk.fund_id in fund_ids][:k]


def _fake_pipeline(items: Sequence[GoldenItem]) -> tuple[Retriever, FakeLLMClient]:
    chunks = {
        item.question: [
            RetrievedChunk(
                chunk_id=f"{item.id}-{index}",
                doc_id=Path(source.doc).stem,
                filename=source.doc,
                fund_id=item.fund_id or "dry-run",
                page_number=source.pages[0],
                chunk_index=0,
                text=item.expected_answer,
                token_count=1,
                score=1.0,
                retriever="vector",
            )
            for index, source in enumerate(item.sources)
        ]
        for item in items
        if item.sources
    }
    answers = [
        RAGAnswer(answer=item.expected_answer, cited_chunk_ids=[chunk.chunk_id for chunk in found])
        for item in items
        if not is_personal_advice_request(item.question) and (found := chunks.get(item.question))
    ]
    return _FakeRetriever(chunks), FakeLLMClient(answers)


async def _fake_scorer(
    question: str, answer: str, reference: str, contexts: list[str]
) -> dict[str, float | None]:
    return {"faithfulness": float(answer in contexts) if answer else None}


def load_experiments(path: Path) -> list[Experiment]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    experiments = ExperimentMatrix.model_validate(payload).experiments
    if len({experiment.name for experiment in experiments}) != len(experiments):
        raise ValueError("Os nomes das configurações devem ser únicos.")
    hybrid_options = {exp.reranker for exp in experiments if exp.retrieval == "hybrid"}
    if "none" not in hybrid_options or len(hybrid_options) < 2:
        raise ValueError("Inclua configurações híbridas com e sem reranking.")
    return experiments


async def run_experiment(
    experiment: Experiment,
    base_settings: Settings,
    items: Sequence[GoldenItem],
    *,
    dataset: Path,
    faithfulness: bool,
    dry_run: bool,
) -> ExperimentResult:
    settings = base_settings.model_copy(
        update={
            "reranker": experiment.reranker,
            "agent_mode": "simple",
            "langfuse_enabled": False,
        }
    )
    if dry_run:
        settings.min_evidence_score = 0.0
    engine = create_engine(settings)
    sessions = create_session_factory(engine)
    container = Container(settings, engine, sessions)
    async with open_eval_client(container) as client:
        if dry_run:
            retriever, container._llm = _fake_pipeline(items)
        else:
            retriever = build_retriever(
                settings,
                mode=experiment.retrieval,
                session_factory=sessions,
                embedder=container.embedder() if experiment.retrieval != "bm25" else None,
            )
        retrieval_report = await run_retrieval_eval(retriever, items, config=experiment.name)
        score = None
        if faithfulness:
            recorder = RecordingRetriever(retriever)
            container._retriever = recorder
            scorer = (
                _fake_scorer if dry_run else build_scorer(container.llm(), container.embedder())
            )
            ragas_report = await run_ragas_eval(
                client,
                recorder,
                scorer,
                items,
                config=experiment.name,
                dataset=str(dataset),
                pipeline="api",
            )
            score = ragas_report.metrics["faithfulness"].mean
    return ExperimentResult(
        experiment,
        retrieval_report.hit_at[5],
        retrieval_report.source_recall_at[5],
        retrieval_report.mrr,
        score,
    )


def render_report(results: Sequence[ExperimentResult], dataset: Path, dry_run: bool) -> str:
    lines = ["# Experimentos de retrieval", "", f"Conjunto `{dataset}`", ""]
    if dry_run:
        lines.extend(["Execução de teste com fakes. As pontuações são sintéticas.", ""])
    lines.extend(
        [
            "| Configuração | Retrieval | Reranker | hit@5 | source_recall@5 "
            "| MRR | Faithfulness |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for result in results:
        exp = result.experiment
        faithfulness = "—" if result.faithfulness is None else f"{result.faithfulness:.3f}"
        lines.append(
            f"| {exp.name} | {exp.retrieval} | {exp.reranker} | "
            f"{result.hit_at_5:.3f} | {result.source_recall_at_5:.3f} | "
            f"{result.mrr:.3f} | {faithfulness} |"
        )
    baseline = next(
        r for r in results if r.experiment.retrieval == "hybrid" and r.experiment.reranker == "none"
    )
    lines.append("")
    for result in results:
        if result.experiment.retrieval == "hybrid" and result.experiment.reranker != "none":
            lines.append(
                f"- hit@5 de {baseline.hit_at_5:.3f} para {result.hit_at_5:.3f} "
                f"(`{baseline.experiment.name}` → `{result.experiment.name}`)."
            )
    return "\n".join(lines) + "\n"


async def _run(args: argparse.Namespace) -> list[ExperimentResult]:
    experiments = load_experiments(args.experiments)
    items = [item for item in load_golden(args.dataset) if item.kind != "adversarial"]
    items = items[: args.subset]
    if not items:
        raise ValueError("O conjunto precisa incluir itens factuais, comparativos ou de cálculo.")
    settings = get_settings()
    return [
        await run_experiment(
            experiment,
            settings,
            items,
            dataset=args.dataset,
            faithfulness=args.faithfulness,
            dry_run=args.dry_run,
        )
        for experiment in experiments
    ]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compara configurações de retrieval.")
    parser.add_argument("--experiments", type=Path, default=EXPERIMENTS_PATH)
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--out-dir", type=Path, default=RESULTS_DIR)
    parser.add_argument("--subset", type=positive_int)
    parser.add_argument("--faithfulness", action="store_true", help="Inclui a avaliação Ragas.")
    parser.add_argument("--dry-run", action="store_true", help="Usa retrieval e LLM simulados.")
    args = parser.parse_args(argv)
    if args.dataset is None:
        args.dataset = EXAMPLE_PATH if args.dry_run else GOLDEN_PATH
    try:
        results = asyncio.run(_run(args))
        date = datetime.now(UTC).date().isoformat()
        suffix = "_dry-run" if args.dry_run else ""
        report = args.out_dir / f"{date}{suffix}_experiments.md"
        write_text(report, render_report(results, args.dataset, args.dry_run))
    except (OSError, ValueError, RuntimeError, yaml.YAMLError) as exc:
        parser.exit(1, f"Falha nos experimentos ({exc})\n")
    print(f"Relatório comparativo gravado em {report}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
