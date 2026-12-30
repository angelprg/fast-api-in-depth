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
from taskiq import InMemoryBroker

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
        # No test should have to wait long for the error.
        database_pool_timeout=timedelta(seconds=0.5),
    )
    # Jobs are done at once. For a real worker, see `processes.py`.
    broker = InMemoryBroker(await_inplace=True)
    app = create_app(settings, broker)
    app.state.broker = broker
    # The test client does not start and stop the application, so we do it here.
    async with app.router.lifespan_context(app):
        broker.state.sessions = app.state.sessions
        yield app
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    async with engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {tables}"))


@pytest.fixture
async def session(app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.sessions() as session:
        yield session
