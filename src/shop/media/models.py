from datetime import datetime
from uuid import UUID, uuid7

from sqlalchemy import Enum, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from shop.database import Base
from shop.media.formats import ImageFormat


class ProductImage(Base):
    """What we know about an image. The image itself is in the storage."""

    __tablename__ = "product_images"

    id: Mapped[UUID] = mapped_column(
        primary_key=True, init=False, default_factory=uuid7
    )
    product_id: Mapped[UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), index=True
    )
    format: Mapped[ImageFormat] = mapped_column(
        Enum(
            ImageFormat,
            native_enum=False,
            values_callable=lambda formats: [each.value for each in formats],
        )
    )
    created_at: Mapped[datetime] = mapped_column(init=False, server_default=func.now())

    @property
    def key(self) -> str:
        """The name in the storage. Never reused, so browsers may keep it forever."""
        return f"products/{self.product_id}/{self.id}"
