import pytest
from httpx2 import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shop.users.models import User
from shop.users.passwords import hash_password, verify_password

ANA = {"email": "ana@example.com", "password": "correct horse battery"}


async def test_the_response_never_contains_the_password(client: AsyncClient) -> None:
    response = await client.post("/users", json=ANA)

    assert response.status_code == 201
    assert response.json().keys() == {"id", "email", "role", "created_at"}


async def test_only_a_hash_is_stored(
    client: AsyncClient, session: AsyncSession
) -> None:
    await client.post("/users", json=ANA)

    user = (await session.scalars(select(User))).one()

    assert user.password_hash.startswith("$argon2id$")
    assert await verify_password(ANA["password"], user.password_hash)
    assert not await verify_password("wrong", user.password_hash)
    assert user.password_hash not in repr(user)


async def test_equal_passwords_have_different_hashes() -> None:
    assert await hash_password("same") != await hash_password("same")


async def test_an_address_can_register_once_in_any_spelling(
    client: AsyncClient,
) -> None:
    await client.post("/users", json=ANA)

    response = await client.post("/users", json=ANA | {"email": "Ana@Example.com"})

    assert response.status_code == 409


@pytest.mark.parametrize(
    "change", [{"email": "not-an-address"}, {"password": "short"}, {"role": "admin"}]
)
async def test_invalid_input_is_rejected_without_repeating_it(
    client: AsyncClient, change: dict[str, str]
) -> None:
    response = await client.post("/users", json=ANA | change)

    assert response.status_code == 422
    assert ANA["password"] not in response.text
    assert "short" not in response.text
