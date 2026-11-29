from unittest.mock import MagicMock

import pytest

from app.retrieval.base import Retriever
from app.retrieval.bm25 import BM25Retriever


def test_implements_retriever_protocol():
    assert isinstance(BM25Retriever(MagicMock()), Retriever)


@pytest.mark.parametrize("k", [0, -1])
async def test_rejects_non_positive_k_without_opening_session(k):
    session_factory = MagicMock()
    with pytest.raises(ValueError, match="k must be >= 1"):
        await BM25Retriever(session_factory).search("taxa", k=k)
    session_factory.assert_not_called()


@pytest.mark.parametrize("query", ["", "   ", "\n\t"])
async def test_rejects_blank_query_without_opening_session(query):
    session_factory = MagicMock()
    with pytest.raises(ValueError, match="query must not be empty"):
        await BM25Retriever(session_factory).search(query, k=5)
    session_factory.assert_not_called()
