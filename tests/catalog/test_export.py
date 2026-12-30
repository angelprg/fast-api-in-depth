import csv

import pytest
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.export import export_variants
from shop.catalog.models import Product, ProductVariant


@pytest.fixture
async def variants(session: AsyncSession) -> None:
    session.add(
        Product(
            name='Shirt "Classic", blue',
            slug="shirt",
            variants=[
                ProductVariant(
                    sku=f"SHIRT-{size}", name=f"Size {size}", price_minor=1999
                )
                for size in ("L", "M", "S")
            ],
        )
    )
    await session.commit()


@pytest.mark.usefixtures("variants", "everybody_is_staff")
async def test_the_price_list_is_a_csv_file(client: AsyncClient) -> None:
    answer = await client.get("/products/export")

    assert answer.headers["Content-Type"] == "text/csv; charset=utf-8"
    assert "prices.csv" in answer.headers["Content-Disposition"]
    rows = list(csv.reader(answer.text.splitlines()))
    assert rows[0] == ["sku", "product", "variant", "price_minor"]
    assert rows[1] == ["SHIRT-L", 'Shirt "Classic", blue', "Size L", "1999"]
    assert len(rows) == 4


@pytest.mark.usefixtures("variants")
async def test_the_export_arrives_in_pieces(session: AsyncSession) -> None:
    pieces = [piece async for piece in export_variants(session, rows=2)]

    # The header, two rows, and the last one.
    assert [piece.count("\n") for piece in pieces] == [1, 2, 1]


async def test_customers_cannot_export_prices(
    client: AsyncClient, customer: dict[str, str]
) -> None:
    assert (await client.get("/products/export", headers=customer)).status_code == 403
