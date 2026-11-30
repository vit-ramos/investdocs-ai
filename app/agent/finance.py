"""Pure, deterministic financial helpers and a safe arithmetic evaluator.

Conventions:
- Rates and returns are decimal fractions: ``0.008`` means 0.80%.
- A year has 252 business days (Brazilian market convention) and 12 months.
- All results are plain floats, returned unrounded; callers round for display.
- Invalid inputs raise ``ValueError``.
"""

import ast
import math
import operator
from collections.abc import Callable

BUSINESS_DAYS_PER_YEAR = 252
MAX_EXPRESSION_LENGTH = 200
MAX_EXPONENT = 100


def _check_rate(value: float, name: str) -> None:
    if not math.isfinite(value) or value < -1:
        raise ValueError(f"{name} must be a finite number >= -1 (decimal fraction), got {value}")


def annual_to_monthly(rate: float) -> float:
    """Convert an annual rate to its compound-equivalent monthly rate.

    Formula: ``(1 + annual) ** (1/12) - 1``. Example: 12% a.a. -> ~0.9489% a.m.
    """
    _check_rate(rate, "rate")
    return (1 + rate) ** (1 / 12) - 1


def monthly_to_annual(rate: float) -> float:
    """Convert a monthly rate to its compound-equivalent annual rate.

    Formula: ``(1 + monthly) ** 12 - 1``. Example: 1% a.m. -> ~12.6825% a.a.
    """
    _check_rate(rate, "rate")
    return (1 + rate) ** 12 - 1


def annual_to_daily(rate: float, business_days: int = BUSINESS_DAYS_PER_YEAR) -> float:
    """Convert an annual rate to its compound-equivalent daily (business day) rate.

    Formula: ``(1 + annual) ** (1/business_days) - 1``; ``business_days`` defaults to 252.
    """
    _check_rate(rate, "rate")
    if business_days <= 0:
        raise ValueError(f"business_days must be positive, got {business_days}")
    return (1 + rate) ** (1 / business_days) - 1


def net_return_after_admin_fee(
    gross_return: float, admin_fee_annual: float, years: float = 1.0
) -> float:
    """Return after discounting the annual administration fee.

    Simple model: the fee accrues daily on net asset value, so it compounds like a
    rate: ``(1 + gross) * (1 - fee) ** years - 1``. This is an approximation of the
    real daily provisioning (252 business days) and ignores other costs (custody,
    brokerage) and the timing of gross returns within the period.
    Example: 10% gross with a 2% fee over 1 year -> 1.1 * 0.98 - 1 = 7.8%.
    """
    _check_rate(gross_return, "gross_return")
    if not math.isfinite(admin_fee_annual) or not 0 <= admin_fee_annual < 1:
        raise ValueError(f"admin_fee_annual must be in [0, 1), got {admin_fee_annual}")
    if not math.isfinite(years) or years < 0:
        raise ValueError(f"years must be >= 0, got {years}")
    return (1 + gross_return) * (1 - admin_fee_annual) ** years - 1


def performance_fee(gross_return: float, benchmark_return: float, fee_rate: float = 0.20) -> float:
    """Performance fee, as a fraction of net asset value, charged only above the benchmark.

    Formula: ``fee_rate * max(0, gross - benchmark)``. There is no high-water mark
    ("linha d'agua"): past losses are not carried forward, so this overestimates the
    fee for funds that have to recover losses first. Default fee rate is 20%.
    Example: 15% gross vs 10% benchmark at 20% -> 1% of NAV.
    """
    _check_rate(gross_return, "gross_return")
    _check_rate(benchmark_return, "benchmark_return")
    if not math.isfinite(fee_rate) or not 0 <= fee_rate <= 1:
        raise ValueError(f"fee_rate must be in [0, 1], got {fee_rate}")
    return fee_rate * max(0.0, gross_return - benchmark_return)


def ir_regressive_rate(days: int) -> float:
    """Regressive income tax rate on fixed income by holding period in calendar days.

    Up to 180 days: 22.5%; 181-360: 20%; 361-720: 17.5%; above 720: 15%.
    """
    if days < 0:
        raise ValueError(f"days must be >= 0, got {days}")
    if days <= 180:
        return 0.225
    if days <= 360:
        return 0.20
    if days <= 720:
        return 0.175
    return 0.15


def net_return_after_tax(gross_return: float, days: int) -> float:
    """Return after the regressive income tax, which applies only to positive gains.

    Formula: ``gross - rate(days) * max(0, gross)``. Losses are not taxed.
    Example: 10% gross held 400 days -> 10% - 17.5% * 10% = 8.25%.
    """
    _check_rate(gross_return, "gross_return")
    return gross_return - ir_regressive_rate(days) * max(0.0, gross_return)


_BIN_OPS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
}
_UNARY_OPS: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, int | float):
            raise ValueError("only numbers are allowed in expressions")
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_node(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_EXPONENT:
            raise ValueError(f"exponent too large (|exponent| must be <= {MAX_EXPONENT})")
        try:
            result = _BIN_OPS[type(node.op)](left, right)
        except ZeroDivisionError:
            raise ValueError("division by zero") from None
        except OverflowError:
            raise ValueError("result too large") from None
        if isinstance(result, complex):
            raise ValueError("result is not a real number")
        return result
    raise ValueError(f"unsupported element in expression: {type(node).__name__}")


def safe_eval(expression: str) -> float:
    """Evaluate an arithmetic expression without ``eval``/``exec``.

    Allowed: numbers, ``+ - * / ** %``, parentheses and unary ``+``/``-``. Anything
    else (names, calls, attributes, subscripts, lambdas, comprehensions...) is
    rejected. Expressions are limited to 200 characters and ``|exponent| <= 100``.
    All operands are floats, so results cannot grow into huge integers.
    """
    if len(expression) > MAX_EXPRESSION_LENGTH:
        raise ValueError(f"expression too long (max {MAX_EXPRESSION_LENGTH} characters)")
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError:
        raise ValueError("invalid expression syntax") from None
    result = _eval_node(tree)
    if not math.isfinite(result):
        raise ValueError("result is not a finite number")
    return result
