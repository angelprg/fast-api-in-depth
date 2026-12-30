from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

import pytest
from pydantic import ValidationError

from shop.catalog.schemas import ProductCreate, ProductRead


def test_surrounding_spaces_are_removed_from_the_name() -> None:
    product = ProductCreate(name="  Red shirt ", slug="red-shirt")

    assert product.name == "Red shirt"


@pytest.mark.parametrize("slug", ["", "Red-Shirt", "red shirt", "-red", "red--shirt"])
def test_an_invalid_slug_is_rejected(slug: str) -> None:
    with pytest.raises(ValidationError, match="slug"):
        ProductCreate(name="Red shirt", slug=slug)


def test_every_problem_is_reported_at_once() -> None:
    with pytest.raises(ValidationError) as error:
        ProductCreate.model_validate({"name": " ", "slug": "red-shirt", "colour": "x"})

    problems = {(e["loc"], e["type"]) for e in error.value.errors()}
    assert problems == {
        (("name",), "string_too_short"),
        (("colour",), "extra_forbidden"),
    }


def test_reading_an_object_leaves_out_fields_that_are_not_declared() -> None:
    @dataclass
    class StoredProduct:
        id: UUID
        name: str
        slug: str
        description: str
        created_at: datetime
        purchase_cost: int

    stored = StoredProduct(
        id=UUID("019438a0-0000-7000-8000-000000000001"),
        name="Red shirt",
        slug="red-shirt",
        description="",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        purchase_cost=450,
    )

    assert ProductRead.model_validate(stored).model_dump(mode="json") == {
        "id": "019438a0-0000-7000-8000-000000000001",
        "name": "Red shirt",
        "slug": "red-shirt",
        "description": "",
        "created_at": "2026-01-01T00:00:00Z",
    }
