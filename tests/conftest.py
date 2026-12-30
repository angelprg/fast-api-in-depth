"""Fixtures for tests that use PostgreSQL. pytest makes them available to every test."""

from collections.abc import AsyncIterator

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import URL, Connection, make_url, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from shop.config import Settings
from shop.database import get_session
from shop.main import create_app


def alembic_config(connection: Connection) -> Config:
    """Alembic settings that make it work on the given connection."""
    config = Config(toml_file="pyproject.toml")
    config.attributes["connection"] = connection
    return config


def upgrade_to_latest(connection: Connection) -> None:
    command.upgrade(alembic_config(connection), "head")


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    """Run all async tests and fixtures in one asyncio event loop."""
    return "asyncio"


@pytest.fixture(scope="session")
def test_database_url() -> URL:
    """The configured server, but always a database of our own that may be deleted."""
    url = make_url(str(Settings().database_url))
    return url.set(database=f"{url.database}_test")


@pytest.fixture(scope="session")
async def engine(test_database_url: URL) -> AsyncIterator[AsyncEngine]:
    """Create the test database and run all migrations once per test run."""
    # CREATE DATABASE cannot run inside a transaction, hence AUTOCOMMIT.
    admin = create_async_engine(
        test_database_url.set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    name = test_database_url.database
    async with admin.connect() as connection:
        await connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await connection.execute(text(f'CREATE DATABASE "{name}"'))
    await admin.dispose()

    engine = create_async_engine(test_database_url)
    async with engine.begin() as connection:
        await connection.run_sync(upgrade_to_latest)
    yield engine
    await engine.dispose()


@pytest.fixture
async def session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """A session whose changes disappear after the test, even committed ones."""
    async with engine.connect() as connection:
        transaction = await connection.begin()
        # The session works inside the transaction above. Its own commits and
        # rollbacks only affect a savepoint within it.
        async with AsyncSession(
            connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        ) as session:
            yield session
        await transaction.rollback()


@pytest.fixture
def app(session: AsyncSession) -> FastAPI:
    """The application, using the session of the test."""
    app = create_app(Settings(_env_file=None))
    app.dependency_overrides[get_session] = lambda: session
    return app


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """Calls the app in the event loop of the test, so both can share a session."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
