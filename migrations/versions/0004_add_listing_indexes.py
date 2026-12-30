"""add listing indexes

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-30 00:19:55.176179
"""

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_index(
        op.f("ix_product_variants_price_minor"),
        "product_variants",
        ["price_minor"],
        unique=False,
    )
    op.create_index(
        op.f("ix_product_variants_product_id"),
        "product_variants",
        ["product_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_products_category_id_id"),
        "products",
        ["category_id", "id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_products_name_id"), "products", ["name", "id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_products_name_id"), table_name="products")
    op.drop_index(op.f("ix_products_category_id_id"), table_name="products")
    op.drop_index(op.f("ix_product_variants_product_id"), table_name="product_variants")
    op.drop_index(
        op.f("ix_product_variants_price_minor"), table_name="product_variants"
    )
