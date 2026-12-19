"""Per-process, per-IP quota for the public question endpoint."""

from ipaddress import IPv6Address, ip_address
from math import ceil
from time import monotonic
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from app.api.deps import get_settings_dep
from app.core.config import Settings

WINDOW_SECONDS = 60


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

    def consume(self, client: str, limit: int) -> None:
        now = monotonic()
        if self._reset_at <= now:
            self._counts.clear()
            self._reset_at = now + WINDOW_SECONDS

        used = self._counts.get(client, 0)
        if used >= limit:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Limite de perguntas excedido. Tente novamente em instantes.",
                headers={"Retry-After": str(ceil(self._reset_at - now))},
            )
        self._counts[client] = used + 1


async def limit_ask(
    request: Request, settings: Annotated[Settings, Depends(get_settings_dep)]
) -> None:
    limiter: AskRateLimiter = request.app.state.ask_rate_limiter
    limiter.consume(
        _client_ip(request, settings.trust_railway_proxy),
        int(settings.ask_rate_limit.split("/")[0]),
    )
