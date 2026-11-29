import json

import pytest

from app.core.logging import bind_request_id, configure_logging, get_logger


@pytest.fixture(autouse=True)
def _reset_request_id():
    bind_request_id(None)
    yield
    bind_request_id(None)


def _lines(capsys) -> list[dict]:
    out = capsys.readouterr().out
    return [json.loads(line) for line in out.splitlines() if line.startswith("{")]


def test_log_is_json_with_request_id(capsys):
    configure_logging("INFO")
    bind_request_id("req-123")
    get_logger("tests.logging").info("hello", foo="bar")
    (entry,) = _lines(capsys)
    assert entry["event"] == "hello"
    assert entry["foo"] == "bar"
    assert entry["request_id"] == "req-123"
    assert entry["level"] == "info"
    assert entry["logger"] == "tests.logging"
    assert "T" in entry["timestamp"]


def test_no_request_id_when_unbound(capsys):
    configure_logging("INFO")
    get_logger().info("plain")
    (entry,) = _lines(capsys)
    assert "request_id" not in entry


def test_level_filtering(capsys):
    configure_logging("WARNING")
    log = get_logger("x")
    log.info("hidden")
    log.warning("shown")
    entries = _lines(capsys)
    assert [e["event"] for e in entries] == ["shown"]


def test_invalid_level():
    with pytest.raises(ValueError):
        configure_logging("NOPE")
