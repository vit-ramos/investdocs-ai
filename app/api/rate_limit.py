"""Per-IP rate limits and shared daily demo quota for the public question endpoint."""

from ipaddress import IPv6Address, ip_address
from math import ceil
from time import monotonic
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.byok import AskError, ByokCredentials, read_byok
from app.api.deps import ContainerDep
from app.core.logging import get_logger
from app.core.providers import has_demo_key

WINDOW_SECONDS = 60
logger = get_logger(__name__)

_UTC_DAY = "(statement_timestamp() AT TIME ZONE 'UTC')::date"
_RESERVE_DEMO = text(f"""
    INSERT INTO investdocs_demo_usage (day, used) VALUES ({_UTC_DAY}, 1)
    ON CONFLICT (day) DO UPDATE SET used = investdocs_demo_usage.used + 1
    WHERE investdocs_demo_usage.used < :limit
    RETURNING used
""")
_COUNT_DEMO = text(f"SELECT used FROM investdocs_demo_usage WHERE day = {_UTC_DAY}")


def _client_ip(request: Request, trust_railway_proxy: bool) -> str:
    if trust_railway_proxy:
        # Railway rewrites these headers at public ingress. Reject ambiguous header values.
        for header in ("X-Real-IP", "X-Forwarded-For"):
            values = request.headers.getlist(header)
            if len(values) == 1:
                try:
                    address = ip_address(values[0].strip())
                except ValueError:
                    continue
                if isinstance(address, IPv6Address):
                    if address.scope_id is not None:
                        continue
                    if address.ipv4_mapped is not None:
                        return str(address.ipv4_mapped)
                return str(address)
    return request.client.host if request.client else "unknown"


class AskRateLimiter:
    def __init__(self) -> None:
        self._counts: dict[str, int] = {}
        self._reset_at = 0.0

    def consume(self, client: str, limit: int, *, byok: bool = False) -> None:
        now = monotonic()
        if self._reset_at <= now:
            self._counts.clear()
            self._reset_at = now + WINDOW_SECONDS

        used = self._counts.get(client, 0)
        if used >= limit:
            retry_after = str(ceil(self._reset_at - now))
            if byok:
                raise AskError(
                    429,
                    "byok_ip_rate_limited",
                    "Você atingiu o limite por minuto para perguntas com sua chave.",
                    retry_after,
                )
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Limite de perguntas excedido. Tente novamente em instantes.",
                headers={"Retry-After": retry_after},
            )
        self._counts[client] = used + 1


class DemoDailyQuota:
    """Reserve a question atomically across API workers sharing PostgreSQL."""

    async def consume(self, factory: async_sessionmaker[AsyncSession], limit: int) -> None:
        try:
            async with factory.begin() as session:
                used = await session.scalar(_RESERVE_DEMO, {"limit": limit})
        except (SQLAlchemyError, OSError):
            logger.warning("demo_quota_unavailable")
            raise AskError(
                503, "demo_unavailable", "O demo está indisponível. Use sua chave."
            ) from None
        if used is None:
            raise AskError(
                429,
                "demo_exhausted",
                "O demo atingiu o limite de hoje. Use sua chave para continuar.",
            )

    async def remaining(self, factory: async_sessionmaker[AsyncSession], limit: int) -> int:
        async with factory() as session:
            used = await session.scalar(_COUNT_DEMO)
        return max(0, limit - (used or 0))


def get_demo_quota(request: Request) -> DemoDailyQuota | None:
    return request.app.state.demo_quota


DemoQuotaDep = Annotated[DemoDailyQuota | None, Depends(get_demo_quota)]


def demo_enabled(container: ContainerDep) -> bool:
    return container.settings.demo_daily_limit > 0 and has_demo_key(container.settings)


async def limit_ask(
    request: Request, container: ContainerDep, quota: DemoQuotaDep
) -> ByokCredentials | None:
    settings = container.settings
    credentials = read_byok(request, settings)
    if credentials is None and quota is not None and not demo_enabled(container):
        raise AskError(
            503, "demo_disabled", "O demo está desativado. Use sua chave para perguntar."
        )
    if credentials:
        limiter, limit = request.app.state.byok_rate_limiter, settings.byok_rate_limit
    else:
        limiter, limit = request.app.state.ask_rate_limiter, settings.ask_rate_limit
    limiter.consume(
        _client_ip(request, settings.trust_railway_proxy),
        int(limit.split("/")[0]),
        byok=credentials is not None,
    )
    return credentials
