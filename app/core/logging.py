"""Structured JSON logging with a per-request ``request_id`` context variable."""

import logging
import re
import sys
from collections.abc import Mapping
from contextvars import ContextVar
from typing import Any

import structlog

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
trace_id_var: ContextVar[str | None] = ContextVar("trace_id", default=None)
llm_keys_var: ContextVar[tuple[str, ...]] = ContextVar("llm_keys", default=())
_KEY_PATTERN = re.compile(r"(?:\bsk-[\w-]{12,}|\b(?:AIza|AQ\.)[\w.-]{12,})", re.ASCII)
_HEADER_VALUE = re.compile(
    r"""(?i)(x[-_]llm[-_]api[-_]key['"]?\s*[:=]\s*)(?:'[^']*'|"[^"]*"|[^\s,;}]+)"""
)


def redact_text(value: str) -> str:
    for key in llm_keys_var.get():
        if key:
            value = value.replace(key, "[redacted]")
    value = _HEADER_VALUE.sub(r"\1[redacted]", value)
    return _KEY_PATTERN.sub("[redacted]", value)


def _is_llm_key_header(name: Any) -> bool:
    if isinstance(name, bytes):
        name = name.decode("latin-1")
    return isinstance(name, str) and name.lower().replace("_", "-") == "x-llm-api-key"


def redact_secrets(value: Any) -> Any:
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, Mapping):
        return {
            redact_text(str(key)): redact_secrets(item)
            for key, item in value.items()
            if not _is_llm_key_header(key)
        }
    if isinstance(value, list | tuple):
        if len(value) == 2 and _is_llm_key_header(value[0]):
            return [redact_secrets(value[0]), "[redacted]"]
        return [redact_secrets(item) for item in value]
    if value is None or isinstance(value, bool | int | float):
        return value
    return redact_text(repr(value))


def _redact_log(_logger: Any, _method: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    return redact_secrets(event_dict)


class _RedactStdlibLog(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg, record.args = redact_text(record.getMessage()), ()
        if record.exc_info:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
            record.exc_info = None
        if record.exc_text:
            record.exc_text = redact_text(record.exc_text)
        if record.stack_info:
            record.stack_info = redact_text(record.stack_info)
        return True


def bind_request_id(value: str | None) -> None:
    """Set the request id that is attached to every subsequent log line."""
    request_id_var.set(value)


def get_request_id() -> str | None:
    """Return the current request id, if any."""
    return request_id_var.get()


def _add_request_id(_logger: Any, _method: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    request_id = request_id_var.get()
    if request_id is not None:
        event_dict.setdefault("request_id", request_id)
    return event_dict


def _add_trace_id(_logger: Any, _method: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    trace_id = trace_id_var.get()
    if trace_id is not None:
        event_dict.setdefault("trace_id", trace_id)
    return event_dict


def configure_logging(level: str = "INFO") -> None:
    """Configure structlog (and stdlib logging) to emit JSON lines on stdout."""
    numeric_level = logging.getLevelName(level.upper())
    if not isinstance(numeric_level, int):
        raise ValueError(f"Invalid log level: {level!r}")

    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=numeric_level, force=True)
    for handler in logging.getLogger().handlers:
        handler.addFilter(_RedactStdlibLog())
    structlog.configure(
        processors=[
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _add_request_id,
            _add_trace_id,
            structlog.processors.format_exc_info,
            _redact_log,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=False,
    )


def get_logger(name: str | None = None) -> Any:
    """Return a structlog logger; ``name`` is emitted as the ``logger`` field."""
    logger = structlog.get_logger()
    return logger.bind(logger=name) if name else logger
