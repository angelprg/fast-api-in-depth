from uuid import UUID

from shop.catalog.schemas import ProductRead


class ProductStore:
    """Keeps products in memory. PostgreSQL replaces it in step 17."""

    def __init__(self) -> None:
        self._products: dict[UUID, ProductRead] = {}

    def add(self, product: ProductRead) -> None:
        self._products[product.id] = product

    def get(self, product_id: UUID) -> ProductRead | None:
        return self._products.get(product_id)

    def list_first(self, limit: int) -> list[ProductRead]:
        return list(self._products.values())[:limit]
