import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import ProductVariant
from shop.database import SessionFactory, get_sessions


@pytest.fixture
def replica(app: FastAPI) -> list[str]:
    """Notes each time that the replica is used. It is the same database here."""
    used: list[str] = []
    sessions: SessionFactory = app.dependency_overrides[get_sessions]()

    def session_on_replica() -> AsyncSession:
        used.append("replica")
        return sessions()

    app.state.replica_sessions = session_on_replica
    return used


BROWSING = ["/products", "/categories", "/products/search?q=shirt"]


@pytest.mark.parametrize("url", BROWSING)
async def test_visitors_read_from_the_replica(
    client: AsyncClient, replica: list[str], url: str
) -> None:
    assert (await client.get(url)).status_code == 200

    assert replica == ["replica"]


@pytest.mark.parametrize("url", BROWSING)
async def test_whoever_is_logged_in_sees_their_own_changes(
    client: AsyncClient, customer: dict[str, str], replica: list[str], url: str
) -> None:
    assert (await client.get(url, headers=customer)).status_code == 200

    assert replica == []


async def test_a_product_page_never_comes_from_the_replica(
    client: AsyncClient, shirt: ProductVariant, replica: list[str]
) -> None:
    assert (await client.get(f"/products/{shirt.product_id}")).status_code == 200

    assert replica == []
