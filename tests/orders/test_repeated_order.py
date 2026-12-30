import pytest
from httpx2 import AsyncClient

from shop.catalog.models import ProductVariant


@pytest.mark.xfail(strict=True, reason="The cart is empty by then. Step 55 fixes this.")
async def test_a_repeated_request_gets_the_same_answer(
    client: AsyncClient, customer: dict[str, str], shirt: ProductVariant
) -> None:
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)

    first = await client.post("/orders", headers=customer)
    # The answer got lost on its way, so the app of the customer tries again.
    second = await client.post("/orders", headers=customer)

    assert second.status_code == 201
    assert second.json() == first.json()


@pytest.mark.xfail(strict=True, reason="This makes two orders. Step 55 fixes this.")
async def test_a_repeated_request_does_not_order_anything_else(
    client: AsyncClient, customer: dict[str, str], shirt: ProductVariant
) -> None:
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)

    await client.post("/orders", headers=customer)
    # Before the app tries again, something new is put into the cart on the laptop.
    await client.post("/cart/items", json=item, headers=customer)
    await client.post("/orders", headers=customer)

    assert len((await client.get("/orders", headers=customer)).json()) == 1
    assert len((await client.get("/cart", headers=customer)).json()["lines"]) == 1
