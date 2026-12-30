from collections.abc import Awaitable, Callable

from httpx2 import AsyncClient

from shop.catalog.models import ProductVariant

KEY = {"Idempotency-Key": "0199-order-from-the-phone"}


async def test_a_repeated_request_gets_the_same_answer(
    client: AsyncClient,
    customer: dict[str, str],
    shirt: ProductVariant,
    do_jobs: Callable[[], Awaitable[int]],
) -> None:
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)

    first = await client.post("/orders", headers=customer | KEY)
    # The answer got lost on its way, so the app of the customer tries again.
    second = await client.post("/orders", headers=customer | KEY)

    assert second.status_code == 201
    assert second.json() == first.json()
    # Only one event, so the emails are not sent again either.
    assert await do_jobs() == 1


async def test_a_repeated_request_does_not_order_anything_else(
    client: AsyncClient, customer: dict[str, str], shirt: ProductVariant
) -> None:
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)

    await client.post("/orders", headers=customer | KEY)
    # Before the app tries again, something new is put into the cart on the laptop.
    await client.post("/cart/items", json=item, headers=customer)
    await client.post("/orders", headers=customer | KEY)

    assert len((await client.get("/orders", headers=customer)).json()) == 1
    assert len((await client.get("/cart", headers=customer)).json()["lines"]) == 1


async def test_a_failed_order_can_be_repeated_with_the_same_key(
    client: AsyncClient, customer: dict[str, str], shirt: ProductVariant
) -> None:
    failed = await client.post("/orders", headers=customer | KEY)
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)
    repeated = await client.post("/orders", headers=customer | KEY)

    assert (failed.status_code, repeated.status_code) == (409, 201)


async def test_customers_do_not_share_their_keys(
    client: AsyncClient,
    customer: dict[str, str],
    log_in_as: Callable[[str], Awaitable[dict[str, str]]],
    shirt: ProductVariant,
) -> None:
    orders = []
    for headers in (customer, await log_in_as("bob@example.com")):
        item = {"variant_id": str(shirt.id)}
        await client.post("/cart/items", json=item, headers=headers)
        orders.append((await client.post("/orders", headers=headers | KEY)).json())

    assert orders[0]["id"] != orders[1]["id"]
