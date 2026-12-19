import httpx

from app.api.deps import Container
from app.api.main import create_app
from app.core.config import Settings


def client(**kw) -> httpx.AsyncClient:
    container = Container(
        settings=Settings(_env_file=None, **kw),
        engine=None,  # type: ignore[arg-type]
        session_factory=None,  # type: ignore[arg-type]
    )
    app = create_app(container=container)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def preflight(c, origin):
    return await c.options(
        "/ask",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": (
                "content-type,x-api-key,x-llm-provider,x-llm-api-key,x-llm-model"
            ),
        },
    )


async def test_default_origin_allowed():
    async with client() as c:
        r = await preflight(c, "http://localhost:3000")
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "POST" in r.headers["access-control-allow-methods"]
    assert "PUT" not in r.headers["access-control-allow-methods"]
    assert "access-control-allow-credentials" not in r.headers


async def test_other_origin_rejected_and_custom_list():
    async with client(cors_origins="https://a.test, https://b.test") as c:
        assert (await preflight(c, "https://b.test")).status_code == 200
        bad = await preflight(c, "http://localhost:3000")
    assert bad.status_code == 400
    assert "access-control-allow-origin" not in bad.headers


async def test_simple_request_gets_cors_header():
    async with client() as c:
        r = await c.get("/health", headers={"Origin": "http://localhost:3000"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
