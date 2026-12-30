from uuid import uuid7

import pytest
from httpx2 import AsyncClient


async def test_a_broken_rule_becomes_a_problem_response(client: AsyncClient) -> None:
    product_id = uuid7()

    response = await client.get(f"/products/{product_id}")

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json() == {
        "title": "Not Found",
        "status": 404,
        "detail": f"There is no product with id {product_id}.",
    }


@pytest.mark.usefixtures("everybody_is_staff")
async def test_invalid_input_is_located_but_not_repeated(client: AsyncClient) -> None:
    response = await client.post("/products", json={"name": "Red", "slug": "My Secret"})

    assert response.status_code == 422
    assert response.json()["errors"][0]["location"] == ["body", "slug"]
    assert "My Secret" not in response.text


@pytest.mark.parametrize(
    ("method", "path", "status"), [("GET", "/nowhere", 404), ("PUT", "/health", 405)]
)
async def test_errors_from_the_framework_use_the_same_format(
    client: AsyncClient, method: str, path: str, status: int
) -> None:
    response = await client.request(method, path)

    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    assert ("allow" in response.headers) == (status == 405)


async def test_the_documentation_describes_the_error_format(
    client: AsyncClient,
) -> None:
    schema = (await client.get("/openapi.json")).json()

    response = schema["paths"]["/products"]["post"]["responses"]["422"]
    content = next(iter(response["content"].values()))
    assert content["schema"] == {"$ref": "#/components/schemas/Problem"}
    assert "HTTPValidationError" not in schema["components"]["schemas"]
