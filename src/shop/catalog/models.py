from datetime import datetime
from uuid import UUID, uuid7

from sqlalchemy import CheckConstraint, Computed, ForeignKey, Index, func
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from shop.database import Base


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[UUID] = mapped_column(
        primary_key=True, init=False, default_factory=uuid7
    )
    name: Mapped[str]
    slug: Mapped[str] = mapped_column(unique=True)


# The words of a product. Weight A marks those from the name as more important than
# those from the description, which get B.
SEARCH_VECTOR = (
    "setweight(to_tsvector('english', name), 'A') || "
    "setweight(to_tsvector('english', description), 'B')"
)


class Product(Base):
    __tablename__ = "products"
    # The order of the columns matters: first what a query fixes, then what it sorts by.
    __table_args__ = (
        Index(None, "category_id", "id"),
        Index(None, "name", "id"),
        # GIN lists, for every word, the products that contain it.
        Index(None, "search_vector", postgresql_using="gin"),
    )

    # `init=False` keeps a column out of the constructor. The key is created in Python,
    # so it is known before the row is saved.
    id: Mapped[UUID] = mapped_column(
        primary_key=True, init=False, default_factory=uuid7
    )
    name: Mapped[str]
    slug: Mapped[str] = mapped_column(unique=True)
    description: Mapped[str] = mapped_column(default="")
    # RESTRICT: a category cannot be deleted while products still use it.
    category_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"), default=None
    )
    # PostgreSQL fills this in, so every process uses the same clock.
    created_at: Mapped[datetime] = mapped_column(init=False, server_default=func.now())
    # PostgreSQL calculates this whenever a row is written, so it is never outdated. It
    # only serves the search. `deferred` leaves it out when products are loaded.
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(SEARCH_VECTOR, persisted=True),
        init=False,
        deferred=True,
        deferred_raiseload=True,
    )

    # Counts the changes. SQLAlchemy adds 1 with every UPDATE, and only updates the row
    # if it still has the version that was read.
    version: Mapped[int] = mapped_column(init=False, server_default="1")
    # Ruff asks for a ClassVar here. mypy forbids it, as the base class has none.
    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012

    # Not columns. `lazy="raise"` forbids loading them one by one: every query states
    # what it needs, or fails with a clear error.
    category: Mapped[Category | None] = relationship(init=False, lazy="raise")
    # A product owns its variants: removing one from this list deletes it.
    # `passive_deletes` leaves the rows to ON DELETE CASCADE when the product goes.
    variants: Mapped[list[ProductVariant]] = relationship(
        default_factory=list,
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ProductVariant.sku",
        lazy="raise",
    )


class ProductVariant(Base):
    """What a customer actually buys, such as the red shirt in size M."""

    __tablename__ = "product_variants"
    __table_args__ = (
        CheckConstraint("price_minor >= 0", name="price_not_negative"),
        # PostgreSQL does not create an index for a foreign key by itself.
        Index(None, "product_id"),
        Index(None, "price_minor"),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True, init=False, default_factory=uuid7
    )
    # Filled in when the variant is added to the `variants` of a product.
    product_id: Mapped[UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), init=False
    )
    sku: Mapped[str] = mapped_column(unique=True)
    # Only the column has another name. In SQL, `name` was too easy to confuse with the
    # one of the product.
    name: Mapped[str] = mapped_column("label")
    # In cents. Whole numbers add up exactly, which `float` does not.
    price_minor: Mapped[int]
