from fastapi.testclient import TestClient

from shop.main import app

# The client calls the app directly, in this process. No server or port is involved.
client = TestClient(app)


def test_health_reports_ok() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_is_documented_in_the_openapi_schema() -> None:
    schema = client.get("/openapi.json").json()

    assert schema["info"]["title"] == "Shop API"
    assert "get" in schema["paths"]["/health"]
