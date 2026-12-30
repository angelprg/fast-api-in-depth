from fastapi.testclient import TestClient

from shop.config import Settings
from shop.main import create_app

# `_env_file=None` keeps a developer's own .env file from changing the results.
settings = Settings(_env_file=None, app_name="Test shop", docs_enabled=True)

# The client calls the app directly, in this process. No server or port is involved.
client = TestClient(create_app(settings))


def test_health_reports_ok() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_is_documented_in_the_openapi_schema() -> None:
    schema = client.get("/openapi.json").json()

    assert schema["info"]["title"] == "Test shop"
    assert "get" in schema["paths"]["/health"]
