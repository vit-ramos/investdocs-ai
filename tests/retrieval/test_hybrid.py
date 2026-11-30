import asyncio
import time

import pytest

from app.core.schemas import RetrievedChunk
from app.retrieval.base import Reranker, Retriever
from app.retrieval.hybrid import HybridRetriever, rrf_fuse


def make_chunk(chunk_id: str, text: str | None = None, retriever: str = "vector") -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        doc_id="D1",
        page_number=1,
        chunk_index=0,
        text=text or f"text of {chunk_id}",
        token_count=3,
        score=0.0,
        retriever=retriever,
        filename="f.pdf",
        fund_id="F1",
    )


def ids(chunks: list[RetrievedChunk]) -> list[str]:
    return [c.chunk_id for c in chunks]


class FakeRetriever:
    """Returns the first `k` of its chunks and records every call."""

    def __init__(
        self,
        chunks: list[RetrievedChunk],
        delay: float = 0.0,
        error: Exception | None = None,
    ) -> None:
        self._chunks = chunks
        self._delay = delay
        self._error = error
        self.calls: list[tuple[str, int, list[str] | None]] = []

    async def search(
        self, query: str, k: int, fund_ids: list[str] | None = None
    ) -> list[RetrievedChunk]:
        self.calls.append((query, k, fund_ids))
        if self._delay:
            await asyncio.sleep(self._delay)
        if self._error is not None:
            raise self._error
        return self._chunks[:k]


class FakeReranker:
    """Reverses the candidates and keeps `top_n`, recording its inputs."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str], int]] = []

    async def rerank(
        self, query: str, chunks: list[RetrievedChunk], top_n: int
    ) -> list[RetrievedChunk]:
        self.calls.append((query, ids(chunks), top_n))
        return list(reversed(chunks))[:top_n]


# --- rrf_fuse -------------------------------------------------------------------------------


def test_rrf_fuse_hand_computed_scores() -> None:
    # A = [a, b, c], B = [b, d], k_rrf = 60
    # a = 1/61                 (rank 1 in A)
    # b = 1/62 + 1/61          (rank 2 in A, rank 1 in B)
    # c = 1/63                 (rank 3 in A)
    # d = 1/62                 (rank 2 in B)
    a, b, c, d = (make_chunk(x) for x in "abcd")
    fused = rrf_fuse([[a, b, c], [b, d]])

    assert ids(fused) == ["b", "a", "d", "c"]
    scores = {chunk.chunk_id: chunk.score for chunk in fused}
    assert scores["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert scores["a"] == pytest.approx(1 / 61)
    assert scores["d"] == pytest.approx(1 / 62)
    assert scores["c"] == pytest.approx(1 / 63)
    assert all(chunk.retriever == "hybrid" for chunk in fused)


def test_rrf_fuse_custom_k_rrf() -> None:
    a, b = make_chunk("a"), make_chunk("b")
    fused = rrf_fuse([[a, b]], k_rrf=10)
    assert [c.score for c in fused] == [pytest.approx(1 / 11), pytest.approx(1 / 12)]


def test_rrf_fuse_deduplicates_and_keeps_first_list_fields() -> None:
    a = make_chunk("a")
    b_in_first = make_chunk("b", text="version from first list")
    b_in_second = make_chunk("b", text="version from second list", retriever="bm25")
    fused = rrf_fuse([[a, b_in_first], [b_in_second]])

    assert ids(fused) == ["b", "a"]
    assert len(fused) == 2
    assert fused[0].text == "version from first list"
    assert fused[0].retriever == "hybrid"


def test_rrf_fuse_counts_duplicate_within_one_list_once() -> None:
    a, b = make_chunk("a"), make_chunk("b")
    fused = rrf_fuse([[a, b, a]])

    scores = {chunk.chunk_id: chunk.score for chunk in fused}
    assert scores["a"] == pytest.approx(1 / 61)  # rank 1 only, the second copy is ignored
    assert scores["b"] == pytest.approx(1 / 62)


def test_rrf_fuse_weights_scale_each_list() -> None:
    # weights = [2.0, 1.0]
    # a = 2/61; b = 2/62 + 1/61; c = 2/63; d = 1/62
    a, b, c, d = (make_chunk(x) for x in "abcd")
    fused = rrf_fuse([[a, b, c], [b, d]], weights=[2.0, 1.0])

    assert ids(fused) == ["b", "a", "c", "d"]
    scores = {chunk.chunk_id: chunk.score for chunk in fused}
    assert scores["b"] == pytest.approx(2 / 62 + 1 / 61)
    assert scores["a"] == pytest.approx(2 / 61)
    assert scores["c"] == pytest.approx(2 / 63)
    assert scores["d"] == pytest.approx(1 / 62)


def test_rrf_fuse_tie_broken_by_best_individual_rank() -> None:
    # k_rrf=0 keeps the arithmetic exact:
    # x: rank 2 in list 1 with weight 1.0 -> 1.0 / 2 = 0.5
    # y: rank 1 in list 2 with weight 0.5 -> 0.5 / 1 = 0.5
    # Same score, so y wins on its better rank, even though "x" < "y" alphabetically.
    x = make_chunk("x")
    y = make_chunk("y")
    # "f" is a filler with score 1.0 that always comes first.
    filler = make_chunk("f")
    fused = rrf_fuse([[filler, x], [y]], k_rrf=0, weights=[1.0, 0.5])

    assert ids(fused) == ["f", "y", "x"]
    assert fused[1].score == fused[2].score == 0.5


def test_rrf_fuse_tie_broken_by_chunk_id() -> None:
    z = make_chunk("z")
    a = make_chunk("a")
    fused = rrf_fuse([[z], [a]])

    assert ids(fused) == ["a", "z"]
    assert fused[0].score == fused[1].score == pytest.approx(1 / 61)


def test_rrf_fuse_is_deterministic() -> None:
    lists = [[make_chunk("q"), make_chunk("m")], [make_chunk("m"), make_chunk("b")]]
    assert ids(rrf_fuse(lists)) == ids(rrf_fuse(lists))


def test_rrf_fuse_empty_inputs() -> None:
    assert rrf_fuse([]) == []
    assert rrf_fuse([[], []]) == []
    fused = rrf_fuse([[], [make_chunk("a")]])
    assert ids(fused) == ["a"]
    assert fused[0].score == pytest.approx(1 / 61)


def test_rrf_fuse_rejects_mismatched_weights() -> None:
    with pytest.raises(ValueError):
        rrf_fuse([[make_chunk("a")]], weights=[1.0, 2.0])


# --- HybridRetriever ------------------------------------------------------------------------


def test_hybrid_retriever_satisfies_protocol() -> None:
    hybrid = HybridRetriever([FakeRetriever([])])
    assert isinstance(hybrid, Retriever)


def test_hybrid_retriever_rejects_invalid_arguments() -> None:
    with pytest.raises(ValueError):
        HybridRetriever([])
    with pytest.raises(ValueError):
        HybridRetriever([FakeRetriever([])], weights=[1.0, 2.0])
    with pytest.raises(ValueError):
        HybridRetriever([FakeRetriever([])], candidate_k=0)


async def test_hybrid_search_rejects_k_below_one() -> None:
    hybrid = HybridRetriever([FakeRetriever([make_chunk("a")])])
    with pytest.raises(ValueError):
        await hybrid.search("q", 0)


async def test_hybrid_runs_retrievers_concurrently() -> None:
    delay = 0.3
    first = FakeRetriever([make_chunk("a")], delay=delay)
    second = FakeRetriever([make_chunk("b")], delay=delay)
    hybrid = HybridRetriever([first, second])

    started = time.perf_counter()
    result = await hybrid.search("q", 5)
    elapsed = time.perf_counter() - started

    assert elapsed < 2 * delay - 0.1  # sequential execution would take ~0.6 s
    assert sorted(ids(result)) == ["a", "b"]


async def test_hybrid_passes_candidate_k_and_fund_ids() -> None:
    first = FakeRetriever([make_chunk("a")])
    second = FakeRetriever([make_chunk("b")])
    hybrid = HybridRetriever([first, second])

    await hybrid.search("q", 2, fund_ids=["F1"])
    assert first.calls == [("q", 20, ["F1"])]  # max(2 * 3, 20)
    assert second.calls == [("q", 20, ["F1"])]

    await hybrid.search("q", 2)
    assert first.calls[-1] == ("q", 20, None)

    explicit = HybridRetriever([first, second], candidate_k=7)
    await explicit.search("q", 2, fund_ids=None)
    assert first.calls[-1] == ("q", 7, None)
    assert second.calls[-1] == ("q", 7, None)


async def test_hybrid_default_candidate_k_grows_with_k() -> None:
    fake = FakeRetriever([make_chunk("a")])
    await HybridRetriever([fake]).search("q", 10)
    assert fake.calls[-1][1] == 30  # max(10 * 3, 20)


async def test_hybrid_cuts_fused_results_to_k() -> None:
    first = FakeRetriever([make_chunk("a"), make_chunk("b"), make_chunk("c")])
    second = FakeRetriever([make_chunk("c"), make_chunk("d"), make_chunk("e")])
    hybrid = HybridRetriever([first, second])

    result = await hybrid.search("q", 2)

    assert len(result) == 2
    # c is rank 3 in the first list and rank 1 in the second, so it has the best fused score.
    # a (rank 1 only) is next; b and d tie at 1/62 and are cut off.
    assert ids(result) == ["c", "a"]
    assert all(chunk.retriever == "hybrid" for chunk in result)


async def test_hybrid_uses_weights() -> None:
    first = FakeRetriever([make_chunk("a"), make_chunk("b")])
    second = FakeRetriever([make_chunk("b"), make_chunk("a")])
    hybrid = HybridRetriever([first, second], weights=[1.0, 0.5])

    result = await hybrid.search("q", 2)
    assert ids(result) == ["a", "b"]  # a = 1/61 + 0.5/62 > b = 1/62 + 0.5/61


async def test_hybrid_reranks_fused_candidates_with_top_n_k() -> None:
    first = FakeRetriever([make_chunk("a"), make_chunk("b")])
    second = FakeRetriever([make_chunk("c")])
    reranker = FakeReranker()
    hybrid = HybridRetriever([first, second], reranker=reranker)

    result = await hybrid.search("pergunta", 2)

    assert isinstance(reranker, Reranker)
    assert reranker.calls == [("pergunta", ["a", "c", "b"], 2)]
    assert ids(result) == ["b", "c"]  # reversed fused list, cut to top_n=k


async def test_hybrid_propagates_retriever_errors() -> None:
    failing = FakeRetriever([], error=RuntimeError("index unavailable"))
    hybrid = HybridRetriever([FakeRetriever([make_chunk("a")]), failing])

    with pytest.raises(RuntimeError, match="index unavailable"):
        await hybrid.search("q", 3)
