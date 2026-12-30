import asyncio

from httpx2 import AsyncClient

from shop.catalog.models import ProductVariant


async def test_simultaneous_repetitions_make_one_order(
    client: AsyncClient, customer: dict[str, str], shirt: ProductVariant
) -> None:
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)

    headers = customer | {"Idempotency-Key": "0199-order-from-the-phone"}
    answers = await asyncio.gather(
        *(client.post("/orders", headers=headers) for _ in range(5))
    )

    assert {answer.status_code for answer in answers} == {201}
    assert len({answer.json()["id"] for answer in answers}) == 1
