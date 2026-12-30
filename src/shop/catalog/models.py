from datetime import datetime
from uuid import UUID, uuid7

from sqlalchemy import ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from shop.database import Base


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[UUID] = mapped_column(
        primary_key=True, init=False, default_factory=uuid7
    )
    name: Mapped[str]
    slug: Mapped[str] = mapped_column(unique=True)


class Product(Base):
    __tablename__ = "products"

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

    # Not a column: SQLAlchemy finds the category through the foreign key when asked.
    category: Mapped[Category | None] = relationship(init=False)
