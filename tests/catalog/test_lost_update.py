import pytest
from httpx2 import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Product

pytestmark = pytest.mark.usefixtures("everybody_is_staff")

SHIRT = {"name": "Shirt", "slug": "shirt", "description": "A shirt."}


async def add_sentence(client: AsyncClient, seen: Response, sentence: str) -> Response:
    """What an editor does: extend the text on the screen, and save it."""
    return await client.patch(
        f"/products/{seen.json()['id']}",
        json={"description": f"{seen.json()['description']} {sentence}"},
        headers={"If-Match": seen.headers["ETag"]},
    )


async def test_nobody_overwrites_changes_they_have_not_seen(
    client: AsyncClient,
) -> None:
    url = f"/products/{(await client.post('/products', json=SHIRT)).json()['id']}"
    seen_by_ana = await client.get(url)
    seen_by_ben = await client.get(url)

    saved = await add_sentence(client, seen_by_ana, "Made of cotton.")
    refused = await add_sentence(client, seen_by_ben, "Washable.")
    # Ben loads the page again, and sees the sentence of Ana.
    second_try = await add_sentence(client, await client.get(url), "Washable.")

    statuses = (saved.status_code, refused.status_code, second_try.status_code)
    assert statuses == (200, 412, 200)
    description = (await client.get(url)).json()["description"]
    assert description == "A shirt. Made of cotton. Washable."


async def test_a_change_must_name_the_version_it_is_based_on(
    client: AsyncClient,
) -> None:
    url = f"/products/{(await client.post('/products', json=SHIRT)).json()['id']}"

    assert (await client.patch(url, json={"name": "Coat"})).status_code == 428


async def test_a_new_variant_is_a_new_version(client: AsyncClient) -> None:
    created = await client.post("/products", json=SHIRT)
    url = f"/products/{created.json()['id']}"
    variant = {"sku": "SHIRT-M", "name": "Size M", "price_minor": 1999}
    await client.post(f"{url}/variants", json=variant)

    assert (await client.get(url)).headers["ETag"] != created.headers["ETag"]


async def test_the_database_notices_changes_between_reading_and_writing(
    client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    created = await client.post("/products", json=SHIRT)
    seen = created.headers["ETag"]

    # Somebody else saves right after our endpoint has compared the versions.
    async def change_first(
        session: AsyncSession, product: Product, data: object
    ) -> None:
        await session.execute(text("UPDATE products SET version = version + 1"))
        product.name = "Coat"
        await session.flush()

    monkeypatch.setattr("shop.catalog.service.update_product", change_first)
    url = f"/products/{created.json()['id']}"
    answer = await client.patch(url, json={}, headers={"If-Match": seen})

    assert answer.status_code == 409
