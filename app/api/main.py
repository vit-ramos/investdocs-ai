"""FastAPI application: lifespan wiring, request-id middleware and uniform error bodies.

Error responses always look like ``{"error": {"code", "message", "request_id"}}``.
"""

import re
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.agent.prompts import NO_ADVICE_NOTICE
from app.api.byok import LLM_API_KEY_HEADER, LLM_HEADERS, AskError
from app.api.deps import Container
from app.api.rate_limit import AskRateLimiter, DemoDailyQuota
from app.api.routes import router
from app.core.config import Settings, get_settings
from app.core.db import create_engine, create_session_factory
from app.core.logging import (
    configure_logging,
    get_logger,
    get_request_id,
    llm_keys_var,
    redact_text,
    request_id_var,
)

logger = get_logger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"
_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")

_STATUS_CODES = {
    400: "bad_request",
    401: "unauthorized",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    415: "unsupported_media_type",
    422: "validation_error",
    429: "rate_limited",
    503: "unavailable",
}


def error_body(status_code: int, message: str) -> dict:
    return {
        "error": {
            "code": _STATUS_CODES.get(status_code, "error"),
            "message": message,
            "request_id": get_request_id(),
        }
    }


async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    safe_error = isinstance(exc, AskError)
    message = str(exc.detail)
    body = error_body(exc.status_code, message if safe_error else redact_text(message))
    if safe_error:
        body["error"]["code"] = exc.code
    return JSONResponse(
        body,
        status_code=exc.status_code,
        headers=getattr(exc, "headers", None),
    )


async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    message = "; ".join(
        f"{'.'.join(str(p) for p in e['loc'] if p != 'body') or 'body'}: {e['msg']}"
        for e in exc.errors()
    )
    return JSONResponse(error_body(422, redact_text(message)), status_code=422)


async def _unhandled_error(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled_error", error_type=type(exc).__name__)
    return JSONResponse(
        {
            "error": {
                "code": "internal_error",
                "message": "internal server error",
                "request_id": get_request_id(),
            }
        },
        status_code=500,
    )


async def request_id_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    key_token = llm_keys_var.set(tuple(request.headers.getlist(LLM_API_KEY_HEADER)))
    incoming = request.headers.get(REQUEST_ID_HEADER, "")
    request_id = (
        incoming
        if _VALID_REQUEST_ID.fullmatch(incoming) and redact_text(incoming) == incoming
        else uuid.uuid4().hex
    )
    id_token = request_id_var.set(request_id)
    try:
        response = await call_next(request)
    except Exception as exc:  # noqa: BLE001 - turned into a uniform 500 that keeps the id
        response = await _unhandled_error(request, exc)
    finally:
        request_id_var.reset(id_token)
        llm_keys_var.reset(key_token)
    response.headers[REQUEST_ID_HEADER] = request_id
    if request.url.path in {"/ask", "/config/public"}:
        response.headers["Cache-Control"] = "no-store"
    return response


def create_app(
    settings: Settings | None = None,
    container: Container | None = None,
    *,
    enforce_demo_quota: bool | None = None,
) -> FastAPI:
    """Build the public app or use a supplied container for in-process evals/tests.

    In-process callers retain their local answerer without consuming the public demo quota.
    Tests with an injected container can explicitly enable the production quota.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if container is not None:
            yield
            return
        cfg = settings or get_settings()
        configure_logging(cfg.log_level)
        engine = create_engine(cfg)
        app.state.container = Container(
            settings=cfg, engine=engine, session_factory=create_session_factory(engine)
        )
        try:
            yield
        finally:
            app.state.container.tracer().shutdown()
            await engine.dispose()

    app = FastAPI(
        title="InvestDocs AI",
        version="0.1.0",
        description=f"Perguntas sobre documentos públicos de fundos. {NO_ADVICE_NOTICE}",
        lifespan=lifespan,
    )
    if container is not None:
        # Set eagerly: test transports may not run the lifespan.
        app.state.container = container
    app.state.ask_rate_limiter = AskRateLimiter()
    app.state.byok_rate_limiter = AskRateLimiter()
    use_demo_quota = container is None if enforce_demo_quota is None else enforce_demo_quota
    app.state.demo_quota = DemoDailyQuota() if use_demo_quota else None
    app.middleware("http")(request_id_middleware)
    cfg_cors = settings or (container.settings if container is not None else get_settings())
    # Added last = outermost, so preflight requests are answered before anything else.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg_cors.cors_origin_list,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-API-Key", REQUEST_ID_HEADER, *LLM_HEADERS],
        expose_headers=[REQUEST_ID_HEADER, "Retry-After"],
        allow_credentials=False,
    )
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.include_router(router)
    return app


app = create_app()
