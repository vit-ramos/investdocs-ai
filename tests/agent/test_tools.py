import asyncio

import pytest
from pydantic import ValidationError

from app.agent.tools import (
    TOOL_SPECS,
    CalcInput,
    CalcOutput,
    CompareFundsInput,
    CompareFundsOutput,
    SearchDocsInput,
    SearchDocsOutput,
    ToolError,
    calc,
    compare_funds,
    execute_tool,
    search_docs,
)
from app.core.schemas import RetrievedChunk


def make_chunk(fund: str, i: int = 0) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=f"{fund}-{i}",
        doc_id=f"doc-{fund}",
        page_number=1,
        chunk_index=i,
        text=f"texto {fund}",
        token_count=3,
        score=0.9,
        retriever="hybrid",
        filename=f"{fund}.pdf",
        fund_id=fund,
    )


class FakeRetriever:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int, list[str] | None]] = []
        self.in_flight = 0
        self.max_in_flight = 0

    async def search(self, query, k, fund_ids=None):
        self.calls.append((query, k, fund_ids))
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        await asyncio.sleep(0.01)
        self.in_flight -= 1
        funds = fund_ids or ["all"]
        return [make_chunk(funds[0], i) for i in range(k)]


# --- search_docs ---


async def test_search_docs_forwards_args():
    r = FakeRetriever()
    out = await search_docs(r, SearchDocsInput(query="taxa", fund_ids=["A"], k=2))
    assert r.calls == [("taxa", 2, ["A"])]
    assert isinstance(out, SearchDocsOutput)
    assert [c.chunk_id for c in out.chunks] == ["A-0", "A-1"]


async def test_search_docs_defaults():
    r = FakeRetriever()
    await search_docs(r, SearchDocsInput(query="x"))
    assert r.calls == [("x", 8, None)]


@pytest.mark.parametrize("kwargs", [{"query": ""}, {"query": "x", "k": 0}, {"query": "x", "k": 21}])
def test_search_docs_input_validation(kwargs):
    with pytest.raises(ValidationError):
        SearchDocsInput(**kwargs)


# --- compare_funds ---


async def test_compare_funds_one_search_per_fund_in_parallel():
    r = FakeRetriever()
    out = await compare_funds(
        r, CompareFundsInput(fund_ids=["A", "B", "C"], aspect="taxa de administração")
    )
    assert isinstance(out, CompareFundsOutput)
    assert sorted(r.calls) == [
        ("taxa de administração", 3, ["A"]),
        ("taxa de administração", 3, ["B"]),
        ("taxa de administração", 3, ["C"]),
    ]
    assert r.max_in_flight == 3
    assert list(out.by_fund) == ["A", "B", "C"]
    assert all(c.fund_id == fund for fund, cs in out.by_fund.items() for c in cs)


async def test_compare_funds_dedups_fund_ids():
    r = FakeRetriever()
    out = await compare_funds(r, CompareFundsInput(fund_ids=["A", "A"], aspect="x", k_per_fund=1))
    assert len(r.calls) == 1
    assert list(out.by_fund) == ["A"]


@pytest.mark.parametrize("ids", [["A"], list("ABCDEF")])
def test_compare_funds_input_size(ids):
    with pytest.raises(ValidationError):
        CompareFundsInput(fund_ids=ids, aspect="x")


# --- calc ---


def test_calc_each_operation():
    cases = [
        ({"operation": "annual_to_monthly", "rate": 0.12}, 0.009489),
        ({"operation": "monthly_to_annual", "rate": 0.01}, 0.126825),
        ({"operation": "annual_to_daily", "rate": 0.1}, 0.000378),
        (
            {
                "operation": "net_return_after_admin_fee",
                "gross_return": 0.1,
                "admin_fee_annual": 0.02,
            },
            0.078,
        ),
        (
            {"operation": "performance_fee", "gross_return": 0.15, "benchmark_return": 0.10},
            0.01,
        ),
        ({"operation": "ir_regressive_rate", "days": 181}, 0.20),
        ({"operation": "net_return_after_tax", "gross_return": 0.1, "days": 400}, 0.0825),
        ({"operation": "expression", "expression": "(1+0.1)*0.98-1"}, 0.078),
    ]
    for args, expected in cases:
        out = calc(CalcInput(**args))
        assert isinstance(out, CalcOutput)
        assert out.result == pytest.approx(expected, abs=1e-6)
        assert out.explanation


def test_calc_missing_fields_message():
    with pytest.raises(ValidationError, match="missing: gross_return, days"):
        CalcInput(operation="net_return_after_tax")


def test_calc_unknown_operation():
    with pytest.raises(ValidationError):
        CalcInput(operation="nope")


# --- execute_tool ---


async def test_execute_tool_dispatch():
    r = FakeRetriever()
    out = await execute_tool("search_docs", {"query": "q", "k": 1}, r)
    assert isinstance(out, SearchDocsOutput)
    out = await execute_tool("compare_funds", {"fund_ids": ["A", "B"], "aspect": "x"}, r)
    assert isinstance(out, CompareFundsOutput)
    out = await execute_tool("calc", {"operation": "expression", "expression": "2+2"}, r)
    assert isinstance(out, CalcOutput)
    assert out.result == 4


async def test_execute_tool_unknown_name():
    with pytest.raises(ToolError, match="Unknown tool 'nope'"):
        await execute_tool("nope", {}, FakeRetriever())


@pytest.mark.parametrize(
    ("name", "args"),
    [
        ("search_docs", {}),
        ("search_docs", {"query": "x", "k": 99}),
        ("compare_funds", {"fund_ids": ["A"], "aspect": "x"}),
        ("calc", {"operation": "ir_regressive_rate"}),
    ],
)
async def test_execute_tool_invalid_arguments(name, args):
    with pytest.raises(ToolError, match="Invalid arguments"):
        await execute_tool(name, args, FakeRetriever())


@pytest.mark.parametrize(
    "args",
    [
        {"operation": "expression", "expression": "__import__('os')"},
        {"operation": "expression", "expression": "1/0"},
        {"operation": "ir_regressive_rate", "days": -3},
    ],
)
async def test_execute_tool_calculation_error(args):
    with pytest.raises(ToolError, match="Calculation error"):
        await execute_tool("calc", args, FakeRetriever())


# --- specs ---


def test_tool_specs():
    assert [s.name for s in TOOL_SPECS] == ["search_docs", "compare_funds", "calc"]
    for spec in TOOL_SPECS:
        assert spec.description
        assert spec.parameters["type"] == "object"
        assert spec.parameters["properties"]
    by_name = {s.name: s.parameters for s in TOOL_SPECS}
    assert by_name["search_docs"]["required"] == ["query"]
    assert set(by_name["compare_funds"]["required"]) == {"fund_ids", "aspect"}
    assert by_name["calc"]["required"] == ["operation"]
    assert "expression" in by_name["calc"]["properties"]["operation"]["enum"]
