from uuid import uuid7

import pytest
from httpx2 import AsyncClient

pytestmark = pytest.mark.usefixtures("everybody_is_staff")

RED_SHIRT = {"name": "Red shirt", "slug": "red-shirt", "description": "Cotton"}


async def create(client: AsyncClient, **changes: str) -> dict[str, str]:
    response = await client.post("/products", json=RED_SHIRT | changes)
    assert response.status_code == 201
    product: dict[str, str] = response.json()
    return product


async def test_a_created_product_can_be_read_back(client: AsyncClient) -> None:
    product = await create(client)

    assert product["name"] == "Red shirt"
    assert (await client.get(f"/products/{product['id']}")).json() == product


async def test_a_product_can_be_read_by_its_slug(client: AsyncClient) -> None:
    await create(client, slug="blue-shirt")
    product = await create(client)

    response = await client.get("/products/by-slug/red-shirt")

    assert response.json() == product


@pytest.mark.parametrize(("slug", "status"), [("unknown", 404), ("Not a slug", 422)])
async def test_other_slugs_lead_to_no_product(
    client: AsyncClient, slug: str, status: int
) -> None:
    response = await client.get(f"/products/by-slug/{slug}")

    assert response.status_code == status


async def test_the_list_returns_the_newest_products_up_to_the_limit(
    client: AsyncClient,
) -> None:
    for number in range(3):
        await create(client, slug=f"shirt-{number}")

    response = await client.get("/products", params={"limit": 2})

    assert [p["slug"] for p in response.json()["items"]] == ["shirt-2", "shirt-1"]


@pytest.mark.parametrize("limit", ["0", "101", "many"])
async def test_a_limit_out_of_range_is_rejected(
    client: AsyncClient, limit: str
) -> None:
    response = await client.get("/products", params={"limit": limit})

    assert response.status_code == 422


async def test_an_update_changes_only_the_fields_that_were_sent(
    client: AsyncClient,
) -> None:
    product = await create(client)
    url = f"/products/{product['id']}"

    response = await client.patch(
        url, json={"name": "Dark red shirt"}, headers={"If-Match": '"1"'}
    )

    assert response.json() == product | {"name": "Dark red shirt"}
    assert (await client.get(url)).json() == response.json()


async def test_an_update_cannot_set_a_field_to_null(client: AsyncClient) -> None:
    product = await create(client)

    response = await client.patch(
        f"/products/{product['id']}", json={"name": None}, headers={"If-Match": '"1"'}
    )

    assert response.status_code == 422


async def test_a_deleted_product_is_gone(client: AsyncClient) -> None:
    url = f"/products/{(await create(client))['id']}"

    assert (await client.delete(url)).status_code == 204
    assert (await client.get(url)).status_code == 404


@pytest.mark.parametrize("method", ["GET", "PATCH", "DELETE"])
async def test_an_unknown_product_is_not_found(
    client: AsyncClient, method: str
) -> None:
    response = await client.request(
        method, f"/products/{uuid7()}", json={} if method == "PATCH" else None
    )

    assert response.status_code == 404


async def test_a_malformed_id_is_rejected_before_the_endpoint_runs(
    client: AsyncClient,
) -> None:
    response = await client.get("/products/42")

    assert response.status_code == 422
    assert response.json()["errors"][0]["location"] == ["path", "product_id"]


async def test_a_slug_can_only_be_used_once(client: AsyncClient) -> None:
    await create(client, slug="taken")
    other = await create(client, slug="free")

    created = await client.post("/products", json=RED_SHIRT | {"slug": "taken"})
    updated = await client.patch(
        f"/products/{other['id']}", json={"slug": "taken"}, headers={"If-Match": '"1"'}
    )

    assert created.status_code == updated.status_code == 409
    assert "taken" in created.json()["detail"]
