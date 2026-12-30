from uuid import uuid7

import pytest
from fastapi.testclient import TestClient

from shop.config import Settings
from shop.main import create_app


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(_env_file=None)))


def test_a_broken_rule_becomes_a_problem_response(client: TestClient) -> None:
    product_id = uuid7()

    response = client.get(f"/products/{product_id}")

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json() == {
        "title": "Not Found",
        "status": 404,
        "detail": f"There is no product with id {product_id}.",
    }


def test_a_slug_can_only_be_used_once(client: TestClient) -> None:
    body = {"name": "Red shirt", "slug": "red-shirt"}
    client.post("/products", json=body)

    response = client.post("/products", json=body)

    assert response.status_code == 409
    assert response.json()["title"] == "Conflict"


def test_invalid_input_is_located_but_not_repeated(client: TestClient) -> None:
    response = client.post("/products", json={"name": "Red", "slug": "My Secret"})

    assert response.status_code == 422
    assert response.json()["errors"][0]["location"] == ["body", "slug"]
    assert "My Secret" not in response.text


@pytest.mark.parametrize(
    ("method", "path", "status"), [("GET", "/nowhere", 404), ("PUT", "/health", 405)]
)
def test_errors_from_the_framework_use_the_same_format(
    client: TestClient, method: str, path: str, status: int
) -> None:
    response = client.request(method, path)

    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    assert ("allow" in response.headers) == (status == 405)


def test_the_documentation_describes_the_error_format(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()

    response = schema["paths"]["/products"]["post"]["responses"]["422"]
    content = next(iter(response["content"].values()))
    assert content["schema"] == {"$ref": "#/components/schemas/Problem"}
    assert "HTTPValidationError" not in schema["components"]["schemas"]
