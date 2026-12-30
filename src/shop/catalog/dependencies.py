from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header

from shop.catalog import service
from shop.catalog.errors import ProductChangedError, VersionRequiredError
from shop.catalog.models import Product
from shop.database import SessionDep


async def get_existing_product(product_id: UUID, session: SessionDep) -> Product:
    """Load the product named in the path, or answer 404."""
    return await service.get_product(session, product_id)


ExistingProduct = Annotated[Product, Depends(get_existing_product)]


def etag(product: Product) -> str:
    """The version as HTTP wants it, in double quotes."""
    return f'"{product.version}"'


async def get_unchanged_product(
    product: ExistingProduct, if_match: Annotated[str | None, Header()] = None
) -> Product:
    """Load the product, if it still is what the client has seen."""
    if if_match is None:
        raise VersionRequiredError
    if if_match != etag(product):
        raise ProductChangedError
    return product


UnchangedProduct = Annotated[Product, Depends(get_unchanged_product)]
