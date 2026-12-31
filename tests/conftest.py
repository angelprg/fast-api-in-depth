"""Fixtures for tests that use PostgreSQL. pytest makes them available to every test."""

from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from functools import partial
from uuid import uuid7

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient
from mail_server import MailServer
from pydantic import RedisDsn
from redis.asyncio import Redis
from sqlalchemy import URL, Connection, delete, event, make_url, text
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from taskiq import InMemoryBroker

from shop.catalog.models import Product, ProductVariant
from shop.config import Settings
from shop.database import SessionFactory, get_serializable_sessions, get_sessions
from shop.inventory.models import StockItem
from shop.jobs import JobQueue
from shop.main import create_app
from shop.media.formats import ImageFormat
from shop.media.ports import UploadForm
from shop.media.public import FirstImages
from shop.notifications.models import SentEmail
from shop.orders.outbox import publish_saved_events
from shop.orders.ports import MessageLine, OrderMessage
from shop.telemetry import JobContext
from shop.users.dependencies import require_staff
from shop.users.models import User
from shop.users.tokens import create_access_token
from shop.values import Money, Quantity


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
    async with engine.connect() as connection:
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


@pytest.fixture
async def email_sessions(engine: AsyncEngine) -> AsyncIterator[SessionFactory]:
    """Real connections, because both emails need one at the same time."""
    yield async_sessionmaker(engine)
    async with engine.begin() as connection:
        await connection.execute(delete(SentEmail))


@pytest.fixture
def test_redis_url() -> str:
    """The configured server, but always database 1, which may be emptied."""
    host = Settings().redis_url.host
    return f"redis://{host}:{Settings().redis_url.port}/1"


@pytest.fixture
async def redis(test_redis_url: str) -> AsyncIterator[Redis]:
    """An empty Redis database. It has no transactions that could be rolled back."""
    async with Redis.from_url(test_redis_url) as redis:
        await redis.flushdb()
        yield redis


@pytest.fixture
def settings(test_redis_url: str) -> Settings:
    url = RedisDsn(test_redis_url)
    return Settings(_env_file=None, redis_url=url, cache_url=url)


@pytest.fixture
async def build_app(
    connection: AsyncConnection, redis: Redis, settings: Settings
) -> AsyncIterator[Callable[[], FastAPI]]:
    """Builds applications that share a database and Redis, like several processes."""
    apps: list[FastAPI] = []

    # Each request gets a session of its own, as in production, but all of them use the
    # same connection. It has no competitors, so its isolation level is irrelevant.
    def sessions_on_connection() -> SessionFactory:
        return partial(session_on, connection)

    def build() -> FastAPI:
        app = create_app(settings)
        app.dependency_overrides[get_sessions] = sessions_on_connection
        app.dependency_overrides[get_serializable_sessions] = sessions_on_connection
        apps.append(app)
        return app

    yield build
    for app in apps:
        await app.state.login_limiter.redis.aclose()
        await app.state.page_cache.redis.aclose()


@pytest.fixture
def app(build_app: Callable[[], FastAPI]) -> FastAPI:
    return build_app()


@pytest.fixture
def everybody_is_staff(app: FastAPI) -> None:
    """For tests that are not about permissions. See tests/test_permissions.py."""
    app.dependency_overrides[require_staff] = lambda: None


ORDER_MESSAGE = OrderMessage(
    order_id=uuid7(),
    customer_email="ana@example.com",
    lines=[MessageLine("SHIRT-M", "Shirt, Size M", Quantity(2), Money(3998))],
    total=Money(3998),
)


class FakeMessenger:
    """Fulfils the port `OrderMessenger` without sending anything."""

    def __init__(self) -> None:
        self.messages: list[OrderMessage] = []

    async def order_placed(self, message: OrderMessage) -> None:
        self.messages.append(message)


@pytest.fixture
def messenger() -> FakeMessenger:
    return FakeMessenger()


class FakeImageStorage:
    """Fulfils the port `ImageStorage` with a dictionary."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    async def permit_upload(self, key: str, image_format: ImageFormat) -> UploadForm:
        return UploadForm("https://images.example.com", {"key": key})

    async def first_bytes(self, key: str) -> bytes | None:
        return self.files.get(key)

    async def delete(self, key: str) -> None:
        del self.files[key]

    def url(self, key: str) -> str:
        return f"https://images.example.com/{key}"


@pytest.fixture
def image_storage(app: FastAPI) -> FakeImageStorage:
    app.state.image_storage = storage = FakeImageStorage()
    app.state.product_images = FirstImages(storage)
    return storage


@pytest.fixture
def do_jobs(
    connection: AsyncConnection, messenger: FakeMessenger
) -> Callable[[], Awaitable[int]]:
    """Does what the relay and the worker do in production, but only once, and now."""
    sessions = partial(session_on, connection)
    broker = InMemoryBroker(await_inplace=True)
    broker.add_middlewares(JobContext())
    broker.state.sessions = sessions
    broker.state.messenger = messenger
    broker.state.webhooks = None
    return partial(publish_saved_events, sessions, JobQueue(broker))


@pytest.fixture
def mail_server() -> Iterator[MailServer]:
    with MailServer() as server:
        yield server


@pytest.fixture
async def client(
    app: FastAPI, image_storage: FakeImageStorage
) -> AsyncIterator[AsyncClient]:
    """Calls the app in the event loop of the test, so both can share a connection."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture
def log_in_as(
    app: FastAPI, session: AsyncSession
) -> Callable[[str], Awaitable[dict[str, str]]]:
    """Creates a customer, and returns the headers of a request with their token.

    Skips the real login, because hashing a password is slow on purpose.
    """

    async def log_in(email: str) -> dict[str, str]:
        user = User(email=email, password_hash="not a hash")
        session.add(user)
        await session.commit()
        settings: Settings = app.state.settings
        token = create_access_token(
            user.id, settings.jwt_secret, settings.access_token_lifetime
        )
        return {"Authorization": f"Bearer {token}"}

    return log_in


@pytest.fixture
async def customer(
    log_in_as: Callable[[str], Awaitable[dict[str, str]]],
) -> dict[str, str]:
    return await log_in_as("ana@example.com")


@pytest.fixture
async def shirt(session: AsyncSession) -> ProductVariant:
    """A variant that costs 19.99, with 2 pieces in stock."""
    variant = ProductVariant(sku="SHIRT-M", name="Size M", price_minor=1999)
    session.add(Product(name="Shirt", slug="shirt", variants=[variant]))
    await session.flush()
    session.add(StockItem(variant_id=variant.id, on_hand=2))
    await session.commit()
    return variant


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
