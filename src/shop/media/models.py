from datetime import datetime
from uuid import UUID

from sqlalchemy import Enum, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from shop.database import Base
from shop.media.formats import ImageFormat


def image_key(product_id: UUID, image_id: UUID) -> str:
    """The name in the storage. Never reused, so browsers may keep it forever."""
    return f"products/{product_id}/{image_id}"


class ProductImage(Base):
    """What we know about an image. The image itself is in the storage."""

    __tablename__ = "product_images"

    # Chosen before the row exists, because the file is uploaded first.
    id: Mapped[UUID] = mapped_column(primary_key=True)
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
        return image_key(self.product_id, self.id)
