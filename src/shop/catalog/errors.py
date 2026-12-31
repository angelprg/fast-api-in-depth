from uuid import UUID

from shop.errors import (
    ConflictError,
    NotFoundError,
    PreconditionFailedError,
    PreconditionRequiredError,
    ShopError,
)


class ProductNotFoundError(NotFoundError):
    def __init__(self, product_id: UUID) -> None:
        super().__init__(f"There is no product with id {product_id}.")


class ProductSlugNotFoundError(NotFoundError):
    def __init__(self, slug: str) -> None:
        super().__init__(f"There is no product with the slug '{slug}'.")


class SlugTakenError(ConflictError):
    def __init__(self, slug: str) -> None:
        super().__init__(f"The slug '{slug}' is already in use.")


class SkuTakenError(ConflictError):
    def __init__(self, sku: str) -> None:
        super().__init__(f"The SKU '{sku}' is already in use.")


class VariantNotFoundError(NotFoundError):
    def __init__(self, variant_id: UUID) -> None:
        super().__init__(f"The product has no variant with id {variant_id}.")


class CategoryNotFoundError(NotFoundError):
    def __init__(self, category_id: UUID) -> None:
        super().__init__(f"There is no category with id {category_id}.")


class UnknownCategoryError(ShopError):
    """The request itself exists, but names a category that does not."""

    def __init__(self, category_id: UUID | None) -> None:
        super().__init__(f"There is no category with id {category_id}.")


class CategoryInUseError(ConflictError):
    def __init__(self) -> None:
        super().__init__("The category still has products.")


class VersionRequiredError(PreconditionRequiredError):
    def __init__(self) -> None:
        super().__init__("Send the ETag of the product you have seen as If-Match.")


class ProductChangedError(PreconditionFailedError):
    def __init__(self) -> None:
        super().__init__("The product was changed since you loaded it. Load it again.")
