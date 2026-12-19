import json

import pytest

from app.core.schemas import GoldenItem, RetrievedChunk, SourceRef
from app.retrieval.base import Retriever
from eval.retrieval_eval import (
    RetrievalReport,
    load_golden,
    run_retrieval_eval,
    write_report,
)


def chunk(filename: str, page: int, fund_id: str = "F1") -> RetrievedChunk:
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
        fund_id=fund_id,
    )


class FakeRetriever:
    """Retriever returning canned results per query and recording every call."""

    def __init__(self, results: dict[str, list[RetrievedChunk]]) -> None:
        self._results = results
        self.calls: list[dict] = []

    async def search(
        self, query: str, k: int, fund_ids: list[str] | None = None
    ) -> list[RetrievedChunk]:
        self.calls.append({"query": query, "k": k, "fund_ids": fund_ids})
        return self._results.get(query, [])[:k]


def make_items() -> list[GoldenItem]:
    return [
        GoldenItem(
            id="f1",
            question="q-f1",
            expected_answer="a",
            fund_id="F1",
            doc="a.pdf",
            pages=[2],
            kind="factual",
        ),
        GoldenItem(
            id="f2",
            question="q-f2",
            expected_answer="a",
            fund_id="F1",
            doc="a.pdf",
            pages=[5],
            kind="factual",
        ),
        GoldenItem(
            id="c1",
            question="q-c1",
            expected_answer="a",
            fund_id="F2",
            doc="b.pdf",
            pages=[1],
            kind="comparison",
        ),
        GoldenItem(
            id="k1",
            question="q-k1",
            expected_answer="a",
            fund_id="F2",
            doc="b.pdf",
            pages=[4],
            kind="calc",
        ),
        GoldenItem(
            id="adv1",
            question="q-adv",
            expected_answer="",
            fund_id=None,
            doc=None,
            pages=[],
            kind="adversarial",
        ),
    ]


def make_retriever() -> FakeRetriever:
    return FakeRetriever(
        {
            # f1: relevant at position 1
            "q-f1": [chunk("a.pdf", 2)],
            # f2: relevant at position 3
            "q-f2": [chunk("a.pdf", 1), chunk("b.pdf", 5), chunk("a.pdf", 5)],
            # c1: nothing relevant
            "q-c1": [chunk("a.pdf", 1), chunk("a.pdf", 2)],
            # k1: relevant at position 2
            "q-k1": [chunk("x.pdf", 1), chunk("b.pdf", 4)],
            # adversarial: would be relevant-looking, must never be searched
            "q-adv": [chunk("a.pdf", 2)],
        }
    )


def test_fake_retriever_satisfies_protocol() -> None:
    assert isinstance(make_retriever(), Retriever)


async def test_adversarial_items_are_ignored() -> None:
    retriever = make_retriever()
    report = await run_retrieval_eval(retriever, make_items())

    assert report.n_items == 4
    assert [result.id for result in report.items] == ["f1", "f2", "c1", "k1"]
    assert "q-adv" not in [call["query"] for call in retriever.calls]
    assert "adversarial" not in report.by_kind


async def test_search_uses_largest_k() -> None:
    retriever = make_retriever()
    await run_retrieval_eval(retriever, make_items(), ks=(1, 3, 5, 10))
    assert {call["k"] for call in retriever.calls} == {10}


async def test_fund_filter_is_passed_per_item() -> None:
    retriever = make_retriever()
    await run_retrieval_eval(retriever, make_items(), use_fund_filter=True)
    fund_by_query = {call["query"]: call["fund_ids"] for call in retriever.calls}
    assert fund_by_query == {"q-f1": ["F1"], "q-f2": ["F1"], "q-c1": ["F2"], "q-k1": ["F2"]}


async def test_without_fund_filter_no_fund_ids_are_sent() -> None:
    retriever = make_retriever()
    await run_retrieval_eval(retriever, make_items())
    assert all(call["fund_ids"] is None for call in retriever.calls)


async def test_cross_fund_recall_covers_each_source_without_primary_fund_filter() -> None:
    item = GoldenItem(
        id="c2",
        question="q-c2",
        expected_answer="a",
        fund_id="F1",
        sources=[SourceRef(doc="a.pdf", pages=[2]), SourceRef(doc="b.pdf", pages=[4])],
        kind="comparison",
    )
    retriever = FakeRetriever({"q-c2": [chunk("b.pdf", 4, "F2"), chunk("a.pdf", 2, "F1")]})
    report = await run_retrieval_eval(retriever, [item], ks=(1, 2), use_fund_filter=True)

    assert retriever.calls[0]["fund_ids"] is None
    assert report.hit_at == {1: 1.0, 2: 1.0}
    assert report.source_recall_at == {1: 0.5, 2: 1.0}
    assert report.by_kind["comparison"].source_recall_at == report.source_recall_at


async def test_metrics_and_breakdown_by_kind() -> None:
    report = await run_retrieval_eval(make_retriever(), make_items())

    # hits: f1 rank1, f2 rank3, c1 miss, k1 rank2
    assert report.hit_at[1] == pytest.approx(0.25)
    assert report.hit_at[3] == pytest.approx(0.75)
    assert report.hit_at[5] == pytest.approx(0.75)
    assert report.hit_at[10] == pytest.approx(0.75)
    # rr: 1, 1/3, 0, 1/2
    assert report.mrr == pytest.approx(11 / 24)

    assert report.by_kind["factual"].n_items == 2
    assert report.by_kind["factual"].hit_at[1] == pytest.approx(0.5)
    assert report.by_kind["factual"].mrr == pytest.approx(2 / 3)

    assert report.by_kind["comparison"].n_items == 1
    assert report.by_kind["comparison"].hit_at[3] == 0.0
    assert report.by_kind["comparison"].mrr == 0.0

    assert report.by_kind["calc"].hit_at[1] == 0.0
    assert report.by_kind["calc"].hit_at[3] == 1.0
    assert report.by_kind["calc"].mrr == pytest.approx(0.5)


async def test_items_record_first_relevant_rank() -> None:
    report = await run_retrieval_eval(make_retriever(), make_items())
    ranks = {result.id: result.first_relevant_rank for result in report.items}
    assert ranks == {"f1": 1, "f2": 3, "c1": None, "k1": 2}


async def test_empty_items_give_zero_metrics() -> None:
    report = await run_retrieval_eval(make_retriever(), [])
    assert report.n_items == 0
    assert report.mrr == 0.0
    assert report.by_kind == {}


async def test_invalid_ks_raise() -> None:
    with pytest.raises(ValueError):
        await run_retrieval_eval(make_retriever(), make_items(), ks=())


async def test_write_report_creates_json_and_markdown(tmp_path) -> None:
    report = await run_retrieval_eval(make_retriever(), make_items(), config="vector")

    json_path, md_path = write_report(report, out_dir=tmp_path, name="vector_run")

    assert json_path == tmp_path / "vector_run.json"
    assert md_path == tmp_path / "vector_run.md"
    restored = RetrievalReport.model_validate(json.loads(json_path.read_text(encoding="utf-8")))
    assert restored == report

    markdown = md_path.read_text(encoding="utf-8")
    assert "source_recall@1 | source_recall@3 | source_recall@5 | source_recall@10" in markdown
    assert (
        "| Geral | 4 | 0.250 | 0.750 | 0.750 | 0.750 | 0.250 | 0.750 | 0.750 | 0.750 | 0.458 |"
        in (markdown)
    )
    assert "| factual | 2 |" in markdown
    assert "| comparison | 1 |" in markdown
    assert "| calc | 1 |" in markdown


async def test_write_report_defaults_name_to_config(tmp_path) -> None:
    report = await run_retrieval_eval(make_retriever(), make_items(), config="hybrid")
    json_path, md_path = write_report(report, out_dir=tmp_path)
    assert json_path.name == "hybrid.json"
    assert md_path.name == "hybrid.md"


def test_write_report_rejects_path_like_name(tmp_path) -> None:
    report = RetrievalReport(
        config="x",
        use_fund_filter=False,
        ks=[1],
        n_items=0,
        hit_at={1: 0.0},
        source_recall_at={1: 0.0},
        mrr=0.0,
        by_kind={},
        items=[],
    )
    with pytest.raises(ValueError):
        write_report(report, out_dir=tmp_path, name="../escape")


def test_load_golden_reads_jsonl_and_skips_blank_lines(tmp_path) -> None:
    items = make_items()
    path = tmp_path / "golden.jsonl"
    lines = [items[0].model_dump_json(), "", "   ", items[2].model_dump_json()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    loaded = load_golden(path)
    assert [item.id for item in loaded] == ["f1", "c1"]


@pytest.mark.parametrize(
    "bad_line",
    [
        '{"id": "x", "question"',  # malformed JSON
        '{"id": "x", "question": "q", "expected_answer": "a", "kind": "factual"}',  # no source
    ],
)
def test_load_golden_reports_line_number_of_invalid_item(tmp_path, bad_line: str) -> None:
    path = tmp_path / "golden.jsonl"
    valid = make_items()[0].model_dump_json()
    path.write_text(f"{valid}\n\n{bad_line}\n", encoding="utf-8")

    with pytest.raises(ValueError, match=r"golden\.jsonl:3:"):
        load_golden(path)
