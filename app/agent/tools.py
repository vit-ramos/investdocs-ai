"""Agent tools: document search, fund comparison and financial calculations.

Tools receive an injected ``Retriever``; arguments are validated with Pydantic.
``execute_tool`` is the single dispatch entry point used by the agent graph: it raises
``ToolError`` with a friendly message that is sent back to the LLM so it can retry.
"""

import asyncio
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.agent import finance
from app.core.interfaces import ToolSpec
from app.core.schemas import RetrievedChunk
from app.retrieval.base import Retriever


class ToolError(Exception):
    """A tool call failed (unknown tool, invalid arguments or calculation error).

    The message is user/LLM friendly and safe to return as the tool result.
    """


# --- search_docs -----------------------------------------------------------------------


class SearchDocsInput(BaseModel):
    query: str = Field(
        min_length=1,
        description="Texto da busca, em linguagem natural (ex.: 'taxa de administração').",
    )
    fund_ids: list[str] | None = Field(
        default=None, description="Restringe a busca a estes fundos. Omita para buscar em todos."
    )
    k: int = Field(default=8, ge=1, le=20, description="Número de trechos retornados (1 a 20).")


class SearchDocsOutput(BaseModel):
    chunks: list[RetrievedChunk]


async def search_docs(retriever: Retriever, inp: SearchDocsInput) -> SearchDocsOutput:
    chunks = await retriever.search(inp.query, inp.k, inp.fund_ids)
    return SearchDocsOutput(chunks=chunks)


# --- compare_funds ---------------------------------------------------------------------


class CompareFundsInput(BaseModel):
    fund_ids: list[str] = Field(
        min_length=2, max_length=5, description="Identificadores dos fundos a comparar (2 a 5)."
    )
    aspect: str = Field(
        min_length=1,
        description="Aspecto a comparar, ex.: 'taxa de administração', 'política de investimento'.",
    )
    k_per_fund: int = Field(
        default=3, ge=1, le=10, description="Número de trechos retornados por fundo (1 a 10)."
    )


class CompareFundsOutput(BaseModel):
    by_fund: dict[str, list[RetrievedChunk]]


async def compare_funds(retriever: Retriever, inp: CompareFundsInput) -> CompareFundsOutput:
    """Search the same aspect in each fund concurrently (one filtered search per fund)."""
    fund_ids = list(dict.fromkeys(inp.fund_ids))
    results = await asyncio.gather(
        *(retriever.search(inp.aspect, inp.k_per_fund, [fund]) for fund in fund_ids)
    )
    return CompareFundsOutput(by_fund=dict(zip(fund_ids, results, strict=True)))


# --- calc ------------------------------------------------------------------------------

CalcOperation = Literal[
    "annual_to_monthly",
    "monthly_to_annual",
    "annual_to_daily",
    "net_return_after_admin_fee",
    "performance_fee",
    "ir_regressive_rate",
    "net_return_after_tax",
    "expression",
]

# Required argument names per operation (all other fields are optional or defaulted).
_CALC_REQUIRED: dict[str, tuple[str, ...]] = {
    "annual_to_monthly": ("rate",),
    "monthly_to_annual": ("rate",),
    "annual_to_daily": ("rate",),
    "net_return_after_admin_fee": ("gross_return", "admin_fee_annual"),
    "performance_fee": ("gross_return", "benchmark_return"),
    "ir_regressive_rate": ("days",),
    "net_return_after_tax": ("gross_return", "days"),
    "expression": ("expression",),
}


class CalcInput(BaseModel):
    """Flat model with an ``operation`` selector and optional arguments.

    A flat model was chosen over a discriminated union: the JSON schema is a single
    object with simple property types (no ``oneOf``/``$defs``), which LLM providers
    handle more reliably, and the per-operation requirements are enforced by the
    validator, whose error message tells the LLM exactly which fields are missing.
    """

    operation: CalcOperation = Field(
        description=(
            "Operação a executar: annual_to_monthly e monthly_to_annual (usam 'rate'); "
            "annual_to_daily ('rate', opcional 'business_days'); "
            "net_return_after_admin_fee ('gross_return', 'admin_fee_annual', opcional 'years'); "
            "performance_fee ('gross_return', 'benchmark_return', opcional 'fee_rate'); "
            "ir_regressive_rate ('days'); net_return_after_tax ('gross_return', 'days'); "
            "expression ('expression': expressão aritmética)."
        )
    )
    rate: float | None = Field(
        default=None, description="Taxa em fração decimal (0.12 = 12%). Para conversões de taxa."
    )
    gross_return: float | None = Field(
        default=None, description="Rentabilidade bruta em fração decimal (0.10 = 10%)."
    )
    admin_fee_annual: float | None = Field(
        default=None, description="Taxa de administração anual em fração decimal (0.02 = 2%)."
    )
    years: float = Field(default=1.0, description="Prazo em anos (padrão 1).")
    benchmark_return: float | None = Field(
        default=None, description="Rentabilidade do benchmark em fração decimal."
    )
    fee_rate: float = Field(
        default=0.20,
        description="Taxa de performance sobre o excedente do benchmark (padrão 0.20).",
    )
    days: int | None = Field(
        default=None, description="Prazo de aplicação em dias corridos (para IR regressivo)."
    )
    business_days: int = Field(default=252, description="Dias úteis por ano (padrão 252).")
    expression: str | None = Field(
        default=None,
        description="Expressão aritmética (+ - * / ** % e parênteses). Ex.: '(1+0.1)*0.98-1'.",
    )

    @model_validator(mode="after")
    def _check_required(self) -> "CalcInput":
        missing = [f for f in _CALC_REQUIRED[self.operation] if getattr(self, f) is None]
        if missing:
            required = ", ".join(_CALC_REQUIRED[self.operation])
            raise ValueError(
                f"operation '{self.operation}' requires: {required} (missing: {', '.join(missing)})"
            )
        return self


class CalcOutput(BaseModel):
    result: float
    explanation: str


def calc(inp: CalcInput) -> CalcOutput:
    """Run a financial calculation. Raises ``ValueError`` on invalid values."""
    op = inp.operation
    # The validator guarantees the required fields are set; asserts narrow the types.
    if op == "expression":
        assert inp.expression is not None
        result = finance.safe_eval(inp.expression)
        explanation = f"{inp.expression.strip()} = {result}"
    elif op in ("annual_to_monthly", "monthly_to_annual", "annual_to_daily"):
        assert inp.rate is not None
        if op == "annual_to_monthly":
            result = finance.annual_to_monthly(inp.rate)
        elif op == "monthly_to_annual":
            result = finance.monthly_to_annual(inp.rate)
        else:
            result = finance.annual_to_daily(inp.rate, inp.business_days)
        explanation = f"{op}(rate={inp.rate}) = {result}"
    elif op == "net_return_after_admin_fee":
        assert inp.gross_return is not None and inp.admin_fee_annual is not None
        result = finance.net_return_after_admin_fee(
            inp.gross_return, inp.admin_fee_annual, inp.years
        )
        explanation = (
            f"(1 + {inp.gross_return}) * (1 - {inp.admin_fee_annual}) ** {inp.years} - 1 = {result}"
        )
    elif op == "performance_fee":
        assert inp.gross_return is not None and inp.benchmark_return is not None
        result = finance.performance_fee(inp.gross_return, inp.benchmark_return, inp.fee_rate)
        explanation = (
            f"{inp.fee_rate} * max(0, {inp.gross_return} - {inp.benchmark_return}) = {result}"
        )
    elif op == "ir_regressive_rate":
        assert inp.days is not None
        result = finance.ir_regressive_rate(inp.days)
        explanation = f"IR regressivo para {inp.days} dias = {result}"
    else:  # net_return_after_tax
        assert inp.gross_return is not None and inp.days is not None
        result = finance.net_return_after_tax(inp.gross_return, inp.days)
        explanation = (
            f"{inp.gross_return} - IR({inp.days} dias) * max(0, {inp.gross_return}) = {result}"
        )
    return CalcOutput(result=result, explanation=explanation)


# --- specs and dispatch ----------------------------------------------------------------

TOOL_SPECS: list[ToolSpec] = [
    ToolSpec(
        name="search_docs",
        description=(
            "Busca trechos relevantes nos documentos dos fundos (regulamentos, lâminas, "
            "relatórios). Use para responder perguntas sobre taxas, política de investimento, "
            "riscos, prazos etc. Retorna trechos com id, arquivo, página e score."
        ),
        parameters=SearchDocsInput.model_json_schema(),
    ),
    ToolSpec(
        name="compare_funds",
        description=(
            "Compara um aspecto (ex.: 'taxa de administração') entre 2 a 5 fundos, buscando "
            "o mesmo tema em cada um. Retorna os trechos agrupados por fundo."
        ),
        parameters=CompareFundsInput.model_json_schema(),
    ),
    ToolSpec(
        name="calc",
        description=(
            "Faz cálculos financeiros determinísticos: conversão de taxas (anual/mensal/diária), "
            "rentabilidade líquida de taxa de administração e de performance, IR regressivo de "
            "renda fixa e expressões aritméticas. Taxas sempre em fração decimal (0.12 = 12%). "
            "Nunca faça contas de cabeça: use esta ferramenta."
        ),
        parameters=CalcInput.model_json_schema(),
    ),
]

_INPUT_MODELS: dict[str, type[BaseModel]] = {
    "search_docs": SearchDocsInput,
    "compare_funds": CompareFundsInput,
    "calc": CalcInput,
}


def _format_validation_error(tool: str, err: ValidationError) -> str:
    details = "; ".join(
        f"{'.'.join(str(p) for p in e['loc']) or 'arguments'}: {e['msg']}" for e in err.errors()
    )
    return f"Invalid arguments for tool '{tool}': {details}"


async def execute_tool(name: str, arguments: dict[str, Any], retriever: Retriever) -> BaseModel:
    """Validate ``arguments`` and run the named tool.

    Raises ``ToolError`` for unknown tools, invalid arguments or calculation errors.
    """
    model = _INPUT_MODELS.get(name)
    if model is None:
        raise ToolError(f"Unknown tool '{name}'. Available tools: {', '.join(_INPUT_MODELS)}.")
    try:
        inp = model.model_validate(arguments)
    except ValidationError as err:
        raise ToolError(_format_validation_error(name, err)) from err
    if isinstance(inp, SearchDocsInput):
        return await search_docs(retriever, inp)
    if isinstance(inp, CompareFundsInput):
        return await compare_funds(retriever, inp)
    assert isinstance(inp, CalcInput)
    try:
        return calc(inp)
    except ValueError as err:
        raise ToolError(f"Calculation error in '{name}': {err}") from err
