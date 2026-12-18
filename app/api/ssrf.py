"""Allow only public network destinations for PDFs downloaded through the API."""

import asyncio
import socket
from ipaddress import IPv6Address, ip_address, ip_network

import httpx

from app.ingestion.fetch import FetchError

_GLOBAL_IPV6 = ip_network("2000::/3")


def _is_public(host: str) -> bool:
    address = ip_address(host)
    if isinstance(address, IPv6Address):
        if address.ipv4_mapped is not None:
            address = address.ipv4_mapped
        elif address not in _GLOBAL_IPV6 or address.sixtofour or address.teredo:
            return False
    return address.is_global and not address.is_multicast and not address.is_reserved


class PublicPDFTransport(httpx.AsyncHTTPTransport):
    """Resolve each request (including redirects) and connect to an approved literal IP."""

    def __init__(self) -> None:
        # Each hop must use its own TLS hostname, even on shared IPs.
        super().__init__(limits=httpx.Limits(max_keepalive_connections=0), trust_env=False)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        url = request.url
        if url.scheme not in ("http", "https") or not url.host or url.userinfo:
            raise FetchError("A URL de origem deve ser HTTP(S) pública, sem credenciais.")
        hostname = url.raw_host.decode("ascii")
        try:
            async with asyncio.timeout(15):
                records = await asyncio.get_running_loop().getaddrinfo(
                    hostname, url.port, type=socket.SOCK_STREAM
                )
        except (OSError, TimeoutError) as exc:
            raise FetchError("Não foi possível resolver o host da URL de origem.") from exc

        addresses = list(dict.fromkeys(record[4][0] for record in records))
        if not addresses or not all(_is_public(address) for address in addresses):
            raise FetchError("O endereço da URL de origem deve estar na rede pública.")

        # Preserve Host and TLS identity. HTTPX resolves redirects against the original URL.
        pinned = httpx.Request(
            request.method,
            url.copy_with(host=addresses[0]),
            headers=request.headers,
            stream=request.stream,
            extensions={**request.extensions, "sni_hostname": hostname},
        )
        return await super().handle_async_request(pinned)
