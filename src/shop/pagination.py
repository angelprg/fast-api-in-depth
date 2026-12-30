from base64 import urlsafe_b64decode, urlsafe_b64encode

from pydantic import BaseModel

from shop.errors import ShopError


# `[T]` makes the class generic (Python 3.12): `Page[ProductRead]` is a page whose
# items are products. Pydantic checks and documents each such type separately.
class Page[T](BaseModel):
    """One part of a longer list."""

    items: list[T]
    # Send this back as `cursor` to get the next page. It is null on the last one.
    next_cursor: str | None


class InvalidCursorError(ShopError):
    def __init__(self) -> None:
        super().__init__("The cursor is not valid for this list.")


def encode_cursor(position: BaseModel) -> str:
    """Pack a position in a list into text that is safe in a URL.

    This is packaging, not encryption: anybody can read and change it.
    """
    return urlsafe_b64encode(position.model_dump_json().encode()).decode()


# `[P: BaseModel]` allows any type `P` that is a BaseModel. The caller passes the class
# and gets back an object of exactly that class.
def decode_cursor[P: BaseModel](cursor: str, position: type[P]) -> P:
    try:
        return position.model_validate_json(urlsafe_b64decode(cursor))
    except ValueError as error:
        # Both broken Base64 and a failed validation are a ValueError.
        raise InvalidCursorError from error
