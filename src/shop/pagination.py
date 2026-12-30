from pydantic import BaseModel


# `[T]` makes the class generic (Python 3.12): `Page[ProductRead]` is a page whose
# items are products. Pydantic checks and documents each such type separately.
class Page[T](BaseModel):
    """One part of a longer list."""

    items: list[T]
    # How many items there are on all pages together.
    total: int
    limit: int
    offset: int
