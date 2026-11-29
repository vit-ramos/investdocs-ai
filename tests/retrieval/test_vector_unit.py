import pytest
from sqlalchemy.dialects import postgresql

from app.core.fakes import FakeEmbeddingClient
from app.retrieval.base import Retriever
from app.retrieval.vector import VectorRetriever, build_vector_query


def _sql(fund_ids):
    stmt = build_vector_query([0.1, 0.2], 3, fund_ids)
    return str(stmt.compile(dialect=postgresql.dialect()))


def test_query_orders_by_cosine_distance_with_limit():
    sql = _sql(None)
    assert "<=>" in sql
    assert "JOIN documents" in sql
    assert "ORDER BY distance" in sql
    assert "LIMIT" in sql
    assert "fund_id IN" not in sql


def test_query_filters_by_fund():
    assert "documents.fund_id IN" in _sql(["a", "b"])


def test_empty_fund_list_means_no_filter():
    assert "fund_id IN" not in _sql([])


async def test_invalid_arguments():
    r = VectorRetriever(None, FakeEmbeddingClient(dim=4))  # type: ignore[arg-type]
    assert isinstance(r, Retriever)
    with pytest.raises(ValueError, match="k must"):
        await r.search("x", 0)
    with pytest.raises(ValueError, match="query"):
        await r.search("   ", 3)
