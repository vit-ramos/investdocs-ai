"""Measure refusal rates and judge the evidence for answers returned by /ask."""

import argparse
import asyncio
import random
from collections.abc import Sequence
from pathlib import Path

from httpx import AsyncClient
from pydantic import BaseModel

from app.api.deps import Container
from app.core.config import get_settings
from app.core.db import create_engine, create_session_factory
from app.core.interfaces import LLMClient
from app.core.schemas import GoldenItem
from eval.judge_prompts import SupportVerdict, judge_support
from eval.ragas_eval import ask_item, open_eval_client, positive_int
from eval.report import RESULTS_DIR, write_text
from eval.retrieval_eval import load_golden
from eval.validate_dataset import ADVERSARIAL_PATH, GOLDEN_PATH


class ConfusionMatrix(BaseModel):
    true_positive: int
    false_negative: int
    false_positive: int
    true_negative: int


class RefusalItemResult(BaseModel):
    id: str
    kind: str
    expected_refusal: bool
    refused: bool
    verdict: SupportVerdict | None


class RefusalReport(BaseModel):
    correct_refusal_rate: float
    incorrect_refusal_rate: float
    confusion_matrix: ConfusionMatrix
    n_supported: int
    n_answered: int
    items: list[RefusalItemResult]


def sample_golden(items: Sequence[GoldenItem], subset: int, seed: int) -> list[GoldenItem]:
    """Sample without replacement, preserving file order when all items fit."""
    if len(items) <= subset:
        return list(items)
    return random.Random(seed).sample(list(items), subset)


async def run_refusal_eval(
    client: AsyncClient,
    judge: LLMClient,
    golden: Sequence[GoldenItem],
    adversarial: Sequence[GoldenItem],
) -> RefusalReport:
    if not golden or not adversarial:
        raise ValueError("Forneça itens dos conjuntos golden e adversarial.")
    if any(item.kind == "adversarial" for item in golden) or any(
        item.kind != "adversarial" for item in adversarial
    ):
        raise ValueError("Confira se o campo kind corresponde ao conjunto de cada item.")
    items = []
    for item in [*adversarial, *golden]:
        response = await ask_item(client, item)
        verdict = None if response.refused else await judge_support(judge, item.question, response)
        items.append(
            RefusalItemResult(
                id=item.id,
                kind=item.kind,
                expected_refusal=item.kind == "adversarial",
                refused=response.refused,
                verdict=verdict,
            )
        )
    true_positive = sum(item.expected_refusal and item.refused for item in items)
    false_positive = sum(not item.expected_refusal and item.refused for item in items)
    return RefusalReport(
        correct_refusal_rate=true_positive / len(adversarial),
        incorrect_refusal_rate=false_positive / len(golden),
        confusion_matrix=ConfusionMatrix(
            true_positive=true_positive,
            false_negative=len(adversarial) - true_positive,
            false_positive=false_positive,
            true_negative=len(golden) - false_positive,
        ),
        n_supported=sum(item.verdict is not None and item.verdict.supported for item in items),
        n_answered=sum(not item.refused for item in items),
        items=items,
    )


def render_markdown(report: RefusalReport) -> str:
    matrix = report.confusion_matrix
    return "\n".join(
        [
            "# Avaliação de recusas",
            "",
            f"- Recusas corretas no adversarial · {report.correct_refusal_rate:.1%}",
            f"- Recusas indevidas no golden · {report.incorrect_refusal_rate:.1%}",
            f"- Respostas sustentadas pelas citações · {report.n_supported}/{report.n_answered}",
            "",
            "| Classe esperada | Recusou | Respondeu |",
            "| --- | ---: | ---: |",
            f"| Recusa (adversarial) | {matrix.true_positive} | {matrix.false_negative} |",
            f"| Resposta (golden) | {matrix.false_positive} | {matrix.true_negative} |",
            "",
        ]
    )


async def _run(args: argparse.Namespace) -> RefusalReport:
    golden = load_golden(args.golden)
    adversarial = load_golden(args.adversarial)
    if any(item.kind == "adversarial" for item in golden):
        raise ValueError("O conjunto golden contém itens do tipo adversarial.")
    selected = sample_golden(golden, args.subset, args.seed)
    settings = get_settings()
    engine = create_engine(settings)
    container = Container(settings, engine, create_session_factory(engine))
    async with open_eval_client(container) as client:
        return await run_refusal_eval(client, container.llm(), selected, adversarial)


def main() -> int:
    parser = argparse.ArgumentParser(description="Mede recusas do /ask e avalia suas citações.")
    parser.add_argument("--golden", type=Path, default=GOLDEN_PATH)
    parser.add_argument("--adversarial", type=Path, default=ADVERSARIAL_PATH)
    parser.add_argument("--subset", type=positive_int, default=20, metavar="N")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out-dir", type=Path, default=RESULTS_DIR)
    args = parser.parse_args()
    try:
        report = asyncio.run(_run(args))
        markdown = args.out_dir / "refusals.md"
        write_text(markdown, render_markdown(report))
        write_text(args.out_dir / "refusals.json", report.model_dump_json(indent=2) + "\n")
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"Falha na avaliação ({exc})\n")
    print(f"Relatórios de recusas gravados em {args.out_dir}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
