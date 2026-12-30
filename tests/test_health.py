import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine

from shop.config import Settings
from shop.database import create_sessions, get_sessions
from shop.main import create_app

# `_env_file=None` keeps a developer's own .env file from changing the results.
settings = Settings(_env_file=None, app_name="Test shop", docs_enabled=True)

# The client calls the app directly, in this process. No server or port is involved.
simple_client = TestClient(create_app(settings))


def test_health_reports_ok() -> None:
    response = simple_client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_is_documented_in_the_openapi_schema() -> None:
    schema = simple_client.get("/openapi.json").json()

    assert schema["info"]["title"] == "Test shop"
    assert "get" in schema["paths"]["/health"]


async def test_a_process_that_reaches_the_database_is_ready(
    client: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO", logger="shop.request_log")

    response = await client.get("/health/ready")

    assert response.status_code == 200
    # This is asked all the time, and would hide everything else in the log.
    assert caplog.records == []


async def test_without_a_database_the_process_is_alive_but_not_ready(
    app: FastAPI, client: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO", logger="shop.request_log")
    # Nothing listens on port 1.
    nowhere = create_async_engine("postgresql+asyncpg://shop@127.0.0.1:1/shop")
    app.dependency_overrides[get_sessions] = lambda: create_sessions(nowhere)

    assert (await client.get("/health")).status_code == 200
    response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["detail"] == "The database does not answer."
    assert "GET /health/ready" in caplog.messages
