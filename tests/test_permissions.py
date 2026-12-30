from uuid import uuid7

from fastapi import FastAPI
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shop.make_staff import make_staff

# Everything else that changes data must be reserved for the staff. A new endpoint
# fails the test below until somebody protects it, or adds it here on purpose.
OPEN_TO_EVERYBODY = {
    ("POST", "/users"),
    ("POST", "/auth/token"),
    ("POST", "/auth/refresh"),
    ("POST", "/auth/logout"),
}

# A login is enough here, because the token decides whose data is used.
FOR_EVERY_CUSTOMER = {
    ("POST", "/cart/items"),
    ("PUT", "/cart/items/{variant_id}"),
    ("DELETE", "/cart/items/{variant_id}"),
    ("POST", "/orders"),
}

ANA = {"email": "ana@example.com", "password": "correct horse battery"}


def protected_endpoints(app: FastAPI) -> set[tuple[str, str]]:
    """Every method and path that may change something, from the API description."""
    return {
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
        if method != "get"
    } - OPEN_TO_EVERYBODY


async def test_only_staff_can_change_the_shop(
    app: FastAPI, client: AsyncClient, customer: dict[str, str]
) -> None:
    endpoints = protected_endpoints(app)
    assert ("POST", "/products") in endpoints

    for method, path in endpoints:
        url = path.format(
            product_id=uuid7(),
            variant_id=uuid7(),
            category_id=uuid7(),
            order_id=uuid7(),
            image_id=uuid7(),
        )
        anonymous = await client.request(method, url, json={})
        as_customer = await client.request(method, url, json={}, headers=customer)

        assert anonymous.status_code == 401, url
        refused = as_customer.status_code == 403
        assert refused == ((method, path) not in FOR_EVERY_CUSTOMER), url


async def test_a_new_role_counts_immediately(
    client: AsyncClient, session: AsyncSession, customer: dict[str, str]
) -> None:
    shirt = {"name": "Red shirt", "slug": "red-shirt"}
    before = await client.post("/products", json=shirt, headers=customer)

    assert await make_staff(session, "Ana@example.com")
    await session.commit()
    after = await client.post("/products", json=shirt, headers=customer)

    assert (before.status_code, after.status_code) == (403, 201)


async def test_everybody_can_look_at_products(client: AsyncClient) -> None:
    assert (await client.get("/products")).status_code == 200


async def test_nobody_can_register_as_staff(client: AsyncClient) -> None:
    response = await client.post("/users", json=ANA | {"role": "staff"})

    assert response.status_code == 422


async def test_an_unknown_address_cannot_become_staff(session: AsyncSession) -> None:
    assert not await make_staff(session, "nobody@example.com")
