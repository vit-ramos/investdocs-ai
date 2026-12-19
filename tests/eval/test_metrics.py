import pytest

from app.core.schemas import GoldenItem, RetrievedChunk, SourceRef
from eval.metrics import (
    aggregate,
    first_relevant_rank,
    hit_at_k,
    is_relevant,
    item_metrics,
    reciprocal_rank,
    source_recall_at_k,
)


def chunk(filename: str, page: int) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=f"{filename}:{page}:0",
        doc_id=filename,
        page_number=page,
        chunk_index=0,
        text="texto",
        token_count=1,
        score=0.5,
        retriever="vector",
        filename=filename,
        fund_id="F1",
    )


def golden(doc: str | None = "doc.pdf", pages: list[int] | None = None) -> GoldenItem:
    return GoldenItem(
        id="q1",
        question="Qual a taxa?",
        expected_answer="2%",
        fund_id="F1",
        doc=doc,
        pages=[3] if pages is None else pages,
        kind="factual",
    )


OTHER = chunk("outro.pdf", 1)
RIGHT = chunk("doc.pdf", 3)


def test_is_relevant_requires_same_document_and_expected_page() -> None:
    item = golden()
    assert is_relevant(RIGHT, item)
    assert not is_relevant(chunk("doc.pdf", 4), item)  # right doc, wrong page
    assert not is_relevant(chunk("outro.pdf", 3), item)  # right page, wrong doc


def test_is_relevant_accepts_any_expected_page() -> None:
    item = golden(pages=[3, 4])
    assert is_relevant(chunk("doc.pdf", 4), item)


def test_is_relevant_is_false_for_adversarial_item_without_doc() -> None:
    item = GoldenItem(id="adv", question="?", expected_answer="", kind="adversarial")
    assert not is_relevant(RIGHT, item)
    assert source_recall_at_k([RIGHT], item, 1) == 0.0


def test_hit_at_k_relevant_in_position_1() -> None:
    retrieved = [RIGHT, OTHER, OTHER]
    assert hit_at_k(retrieved, golden(), 1) == 1.0
    assert hit_at_k(retrieved, golden(), 5) == 1.0


def test_hit_at_k_relevant_in_position_3() -> None:
    retrieved = [OTHER, OTHER, RIGHT, OTHER, OTHER]
    assert hit_at_k(retrieved, golden(), 1) == 0.0
    assert hit_at_k(retrieved, golden(), 3) == 1.0
    assert hit_at_k(retrieved, golden(), 5) == 1.0


def test_hit_at_k_k_smaller_than_relevant_position_is_miss() -> None:
    retrieved = [OTHER, OTHER, RIGHT]
    assert hit_at_k(retrieved, golden(), 2) == 0.0


def test_hit_at_k_relevant_absent_is_miss() -> None:
    retrieved = [OTHER, chunk("doc.pdf", 9)]
    assert hit_at_k(retrieved, golden(), 10) == 0.0


def test_reciprocal_rank_values() -> None:
    item = golden()
    assert reciprocal_rank([RIGHT, OTHER], item) == 1.0
    assert reciprocal_rank([OTHER, OTHER, RIGHT], item) == pytest.approx(1 / 3)
    assert reciprocal_rank([OTHER, OTHER], item) == 0.0
    assert reciprocal_rank([], item) == 0.0


def test_first_relevant_rank_returns_position_or_none() -> None:
    item = golden()
    assert first_relevant_rank([OTHER, RIGHT, RIGHT], item) == 2
    assert first_relevant_rank([OTHER], item) is None


def test_item_metrics_for_a_single_source() -> None:
    metrics = item_metrics([OTHER, RIGHT], golden(), ks=(1, 3))
    assert metrics == {
        "hit@1": 0.0,
        "hit@3": 1.0,
        "source_recall@1": 0.0,
        "source_recall@3": 1.0,
        "mrr": 0.5,
    }


def test_item_metrics_for_multiple_sources_count_each_source_once() -> None:
    item = GoldenItem(
        id="comparison",
        question="Qual tem a taxa mais alta?",
        expected_answer="O primeiro fundo.",
        kind="comparison",
        sources=[SourceRef(doc="doc.pdf", pages=[3]), SourceRef(doc="outro.pdf", pages=[2, 3])],
    )
    retrieved = [OTHER, chunk("outro.pdf", 2), chunk("outro.pdf", 3), RIGHT]
    assert hit_at_k(retrieved, item, 1) == 0.0
    assert hit_at_k(retrieved, item, 2) == 1.0
    assert reciprocal_rank(retrieved, item) == 0.5
    assert source_recall_at_k(retrieved, item, 1) == 0.0
    assert source_recall_at_k(retrieved, item, 3) == 0.5
    assert source_recall_at_k(retrieved, item, 4) == 1.0


def test_aggregate_averages_rows() -> None:
    rows = [{"hit@1": 1.0, "mrr": 1.0}, {"hit@1": 0.0, "mrr": 0.25}]
    result = aggregate(rows, keys=["hit@1", "mrr"])
    assert result == pytest.approx({"hit@1": 0.5, "mrr": 0.625})


def test_aggregate_without_rows_is_zero() -> None:
    assert aggregate([], keys=["hit@1", "mrr"]) == {"hit@1": 0.0, "mrr": 0.0}
