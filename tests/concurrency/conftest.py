"""Replaces two fixtures for the tests in this folder: here, changes are really saved.

Everywhere else, all requests of a test share one connection and one transaction. They
can never get in each other's way, which is exactly what these tests are about.
"""

from collections.abc import AsyncIterator
from datetime import timedelta

import pytest
from fastapi import FastAPI
from pydantic import PostgresDsn, RedisDsn
from redis.asyncio import Redis
from sqlalchemy import URL, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from shop.config import Settings
from shop.main import create_app
from shop.models import Base


@pytest.fixture
async def app(
    engine: AsyncEngine, redis: Redis, test_database_url: URL, test_redis_url: str
) -> AsyncIterator[FastAPI]:
    """The application as in production, with a connection pool of its own."""
    settings = Settings(
        _env_file=None,
        database_url=PostgresDsn(test_database_url.render_as_string(False)),
        redis_url=RedisDsn(test_redis_url),
        cache_url=RedisDsn(test_redis_url),
        # No test should have to wait long for the error.
        database_pool_timeout=timedelta(seconds=0.5),
    )
    app = create_app(settings)
    # The test client does not start and stop the application, so we do it here.
    async with app.router.lifespan_context(app):
        yield app
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    async with engine.begin() as connection:
        # If a test leaves a transaction open, fail instead of waiting for it forever.
        await connection.execute(text("SET LOCAL lock_timeout = '2s'"))
        await connection.execute(text(f"TRUNCATE {tables}"))


@pytest.fixture
async def session(app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.sessions() as session:
        yield session


@pytest.fixture
def environment(app: FastAPI) -> dict[str, str]:
    """Other processes get the same settings as the application in this one."""
    settings: Settings = app.state.settings
    return {
        "SHOP_DATABASE_URL": str(settings.database_url),
        "SHOP_REDIS_URL": str(settings.redis_url),
        "SHOP_JWT_SECRET": settings.jwt_secret.get_secret_value(),
    }
