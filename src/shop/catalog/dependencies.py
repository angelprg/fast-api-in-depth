from typing import Annotated
from uuid import UUID

from fastapi import Depends

from shop.catalog import service
from shop.catalog.models import Product
from shop.database import SessionDep


async def get_existing_product(product_id: UUID, session: SessionDep) -> Product:
    """Load the product named in the path, or answer 404."""
    return await service.get_product(session, product_id)


ExistingProduct = Annotated[Product, Depends(get_existing_product)]
