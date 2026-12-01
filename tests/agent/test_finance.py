import math

import pytest

from app.agent import finance as f


def test_annual_to_monthly():
    assert f.annual_to_monthly(0.12) == pytest.approx(0.009489, abs=1e-6)
    assert f.annual_to_monthly(0.0) == 0.0


def test_monthly_to_annual():
    assert f.monthly_to_annual(0.01) == pytest.approx(0.126825, abs=1e-6)


def test_roundtrip_monthly_annual():
    assert f.monthly_to_annual(f.annual_to_monthly(0.15)) == pytest.approx(0.15)


def test_annual_to_daily():
    daily = f.annual_to_daily(0.1)
    assert daily == pytest.approx(0.000378, abs=1e-6)
    assert (1 + daily) ** 252 == pytest.approx(1.1)
    assert (1 + f.annual_to_daily(0.1, business_days=365)) ** 365 == pytest.approx(1.1)


def test_annual_to_daily_invalid_business_days():
    with pytest.raises(ValueError, match="business_days"):
        f.annual_to_daily(0.1, business_days=0)


@pytest.mark.parametrize("bad", [-1.01, math.nan, math.inf])
def test_invalid_rates(bad):
    for fn in (f.annual_to_monthly, f.monthly_to_annual, f.annual_to_daily):
        with pytest.raises(ValueError, match="rate"):
            fn(bad)


def test_net_return_after_admin_fee():
    assert f.net_return_after_admin_fee(0.10, 0.02) == pytest.approx(0.078)
    assert f.net_return_after_admin_fee(0.10, 0.02, years=0) == pytest.approx(0.10)
    assert f.net_return_after_admin_fee(0.21, 0.10, years=2) == pytest.approx(1.21 * 0.81 - 1)
    assert f.net_return_after_admin_fee(0.0, 0.0) == 0.0


@pytest.mark.parametrize(
    ("gross", "fee", "years"),
    [(-1.5, 0.02, 1), (0.1, -0.01, 1), (0.1, 1.0, 1), (0.1, math.nan, 1), (0.1, 0.02, -1)],
)
def test_net_return_after_admin_fee_invalid(gross, fee, years):
    with pytest.raises(ValueError):
        f.net_return_after_admin_fee(gross, fee, years)


def test_net_return_after_admin_fee_invalid_years_nan():
    with pytest.raises(ValueError, match="years"):
        f.net_return_after_admin_fee(0.1, 0.02, math.inf)


def test_performance_fee():
    assert f.performance_fee(0.15, 0.10) == pytest.approx(0.01)
    assert f.performance_fee(0.15, 0.10, fee_rate=0.10) == pytest.approx(0.005)
    assert f.performance_fee(0.08, 0.10) == 0.0  # below benchmark: no fee


@pytest.mark.parametrize("fee_rate", [-0.1, 1.1, math.nan])
def test_performance_fee_invalid_rate(fee_rate):
    with pytest.raises(ValueError, match="fee_rate"):
        f.performance_fee(0.1, 0.05, fee_rate)


def test_performance_fee_invalid_returns():
    with pytest.raises(ValueError):
        f.performance_fee(-2, 0.05)
    with pytest.raises(ValueError):
        f.performance_fee(0.1, -2)


@pytest.mark.parametrize(
    ("days", "rate"),
    [
        (0, 0.225),
        (180, 0.225),
        (181, 0.20),
        (360, 0.20),
        (361, 0.175),
        (720, 0.175),
        (721, 0.15),
        (5000, 0.15),
    ],
)
def test_ir_regressive_rate_boundaries(days, rate):
    assert f.ir_regressive_rate(days) == rate


def test_ir_negative_days():
    with pytest.raises(ValueError, match="days"):
        f.ir_regressive_rate(-1)


def test_net_return_after_tax():
    assert f.net_return_after_tax(0.10, 400) == pytest.approx(0.0825)
    assert f.net_return_after_tax(0.10, 100) == pytest.approx(0.07750)
    assert f.net_return_after_tax(-0.05, 100) == -0.05  # losses are not taxed
    with pytest.raises(ValueError):
        f.net_return_after_tax(0.1, -5)
    with pytest.raises(ValueError):
        f.net_return_after_tax(-3, 10)


# --- safe_eval ---


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        ("1 + 2 * 3", 7),
        ("(1 + 2) * 3", 9),
        ("2 ** 10", 1024),
        ("2 ** -2", 0.25),
        ("10 / 4", 2.5),
        ("10 % 4", 2),
        ("-3 + +5", 2),
        ("--2", 2),
        ("(1 + 0.1) * (1 - 0.02) - 1", 0.078),
        ("  1.5e2 ", 150),
        ("2 ** 100", 2.0**100),
    ],
)
def test_safe_eval_ok(expr, expected):
    assert f.safe_eval(expr) == pytest.approx(expected)


@pytest.mark.parametrize(
    "expr",
    [
        "__import__('os').system('ls')",
        "().__class__",
        "a",
        "f(1)",
        "abs(-1)",
        "[1, 2][0]",
        "lambda: 1",
        "[x for x in range(3)]",
        "'abc'",
        "True",
        "1 < 2",
        "1 if 1 else 2",
        "3 // 2",
        "1j",
        "1 +",
        "",
        "x = 1",
        "(-8) ** 0.5",
        "2 ** 101",
        "2 ** -101",
        "10.0 ** 100 * 10.0 ** 100 * 10.0 ** 100 * 10.0 ** 100",
        "1/0",
        "1 % 0",
        "0 ** -1",
        "1 " + "+ 1 " * 100,
    ],
)
def test_safe_eval_rejects(expr):
    with pytest.raises(ValueError):
        f.safe_eval(expr)


def test_safe_eval_error_messages():
    with pytest.raises(ValueError, match="division by zero"):
        f.safe_eval("1/0")
    with pytest.raises(ValueError, match="too long"):
        f.safe_eval("1" * 201)
    with pytest.raises(ValueError, match="exponent"):
        f.safe_eval("2**10000")
    with pytest.raises(ValueError, match="too large"):
        f.safe_eval("1e200 ** 2")
    with pytest.raises(ValueError, match="finite"):
        f.safe_eval("1e308 * 10")
