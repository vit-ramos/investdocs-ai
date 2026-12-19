import asyncio
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.api.byok import AskError
from app.core.config import get_settings
from app.core.db import create_engine, create_session_factory

_ROOT = Path(__file__).resolve().parent.parent


class FakeDemoQuota:
    def __init__(self):
        self.used = 0

    async def consume(self, _factory, limit):
        if self.used >= limit:
            raise AskError(429, "demo_exhausted", "O demo atingiu o limite de hoje. Use sua chave.")
        self.used += 1

    async def remaining(self, _factory, limit):
        return max(0, limit - self.used)


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    """Ensure each test sees settings built from its own environment."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


# --- Integration fixtures (require PostgreSQL + pgvector; only for `integration` tests) ---


async def _reset_schema() -> None:
    engine = create_engine(get_settings())
    try:
        async with engine.begin() as conn:
            await conn.execute(text("DROP SCHEMA public CASCADE"))
            await conn.execute(text("CREATE SCHEMA public"))
    finally:
        await engine.dispose()


def _reset_and_migrate() -> None:
    asyncio.run(_reset_schema())
    cfg = Config(str(_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_ROOT / "app" / "core" / "migrations"))
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session")
def migrated_db() -> None:
    """Recreate the public schema and run `alembic upgrade head` once per test session.

    Runs in a worker thread because env.py calls `asyncio.run`, which cannot be nested in a
    running loop. Uses `DATABASE_URL` (or the default from settings).
    """
    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(_reset_and_migrate).result()
    get_settings.cache_clear()


@pytest.fixture
async def db_engine(migrated_db: None) -> AsyncIterator[AsyncEngine]:
    """Per-test async engine on the migrated database (own loop-bound pool)."""
    engine = create_engine(get_settings())
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
async def db_session(db_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Session on a clean database: tables are truncated before each test."""
    async with db_engine.begin() as conn:
        await conn.execute(text("TRUNCATE TABLE chunks, documents CASCADE"))
    async with create_session_factory(db_engine)() as session:
        yield session
        await session.rollback()
