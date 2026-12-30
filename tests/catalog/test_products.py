from collections.abc import Iterator
from uuid import uuid7

import pytest
from fastapi.testclient import TestClient

from shop.catalog.router import products
from shop.config import Settings
from shop.main import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield TestClient(create_app(Settings(_env_file=None)))
    products.clear()


def test_a_created_product_can_be_read_back(client: TestClient) -> None:
    created = client.post("/products", json={"name": "Red shirt", "slug": "red-shirt"})

    assert created.status_code == 201
    product = created.json()
    assert product["name"] == "Red shirt"
    assert client.get(f"/products/{product['id']}").json() == product


def test_the_list_returns_at_most_limit_products(client: TestClient) -> None:
    for number in range(3):
        client.post("/products", json={"name": "Shirt", "slug": f"shirt-{number}"})

    response = client.get("/products", params={"limit": 2})

    assert [p["slug"] for p in response.json()] == ["shirt-0", "shirt-1"]


@pytest.mark.parametrize("limit", ["0", "101", "many"])
def test_a_limit_out_of_range_is_rejected(client: TestClient, limit: str) -> None:
    assert client.get("/products", params={"limit": limit}).status_code == 422


def test_an_unknown_product_is_not_found(client: TestClient) -> None:
    assert client.get(f"/products/{uuid7()}").status_code == 404


def test_a_malformed_id_is_rejected_before_the_endpoint_runs(
    client: TestClient,
) -> None:
    response = client.get("/products/42")

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "product_id"]
