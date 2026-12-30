from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status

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
    product = store.get(product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return product


ExistingProduct = Annotated[ProductRead, Depends(get_existing_product)]
