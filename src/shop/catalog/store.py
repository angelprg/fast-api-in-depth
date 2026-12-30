from uuid import UUID

from shop.catalog.errors import ProductNotFoundError, SlugTakenError
from shop.catalog.schemas import ProductRead


class ProductStore:
    """Keeps products in memory. PostgreSQL replaces it in step 17."""

    def __init__(self) -> None:
        self._products: dict[UUID, ProductRead] = {}

    def add(self, product: ProductRead) -> None:
        if any(other.slug == product.slug for other in self._products.values()):
            raise SlugTakenError(product.slug)
        self._products[product.id] = product

    def get(self, product_id: UUID) -> ProductRead:
        if product_id not in self._products:
            raise ProductNotFoundError(product_id)
        return self._products[product_id]

    def list_first(self, limit: int) -> list[ProductRead]:
        return list(self._products.values())[:limit]
