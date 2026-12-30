"""Fixtures for tests that use PostgreSQL. pytest makes them available to every test."""

from collections.abc import AsyncIterator, Iterator

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import URL, Connection, event, make_url, text
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    AsyncSession,
    create_async_engine,
)

from shop.config import Settings
from shop.database import get_session
from shop.main import create_app
from shop.users.dependencies import require_staff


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
async def connection(engine: AsyncEngine) -> AsyncIterator[AsyncConnection]:
    """A connection whose changes disappear after the test, even committed ones."""
    async with engine.connect() as connection:
        transaction = await connection.begin()
        yield connection
        await transaction.rollback()


def session_on(connection: AsyncConnection) -> AsyncSession:
    # The session works inside the transaction of the connection. Its own commits and
    # rollbacks only affect a savepoint within it.
    return AsyncSession(
        connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )


@pytest.fixture
async def session(connection: AsyncConnection) -> AsyncIterator[AsyncSession]:
    """A session for the test itself."""
    async with session_on(connection) as session:
        yield session


def build_app(connection: AsyncConnection) -> FastAPI:
    """The application. As in production, each request gets a session of its own."""

    async def get_test_session() -> AsyncIterator[AsyncSession]:
        async with session_on(connection) as session:
            yield session

    app = create_app(Settings(_env_file=None))
    app.dependency_overrides[get_session] = get_test_session
    return app


@pytest.fixture
def app(connection: AsyncConnection) -> FastAPI:
    return build_app(connection)


@pytest.fixture
def everybody_is_staff(app: FastAPI) -> None:
    """For tests that are not about permissions. See tests/test_permissions.py."""
    app.dependency_overrides[require_staff] = lambda: None


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """Calls the app in the event loop of the test, so both can share a connection."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture
def queries(engine: AsyncEngine) -> Iterator[list[str]]:
    """Every SQL statement sent so far. Call `queries.clear()` to start counting."""
    statements: list[str] = []

    def record(
        connection: Connection, cursor: object, statement: str, *rest: object
    ) -> None:
        # Savepoints come from the test setup, not from the application.
        if "SAVEPOINT" not in statement:
            statements.append(statement)

    # Events belong to the synchronous engine inside the async one.
    event.listen(engine.sync_engine, "before_cursor_execute", record)
    yield statements
    event.remove(engine.sync_engine, "before_cursor_execute", record)
