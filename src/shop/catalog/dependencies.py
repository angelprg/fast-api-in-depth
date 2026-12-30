from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request

from shop.catalog.schemas import ProductRead
from shop.catalog.store import ProductStore


def get_product_store(request: Request) -> ProductStore:
    # `app.state` accepts any attribute, so mypy cannot know the type of this one.
    store: ProductStore = request.app.state.product_store
    return store


# The type an endpoint works with, together with how to obtain it.
ProductStoreDep = Annotated[ProductStore, Depends(get_product_store)]


def get_existing_product(product_id: UUID, store: ProductStoreDep) -> ProductRead:
    """Load the product named in the path, or answer 404."""
    return store.get(product_id)


ExistingProduct = Annotated[ProductRead, Depends(get_existing_product)]
