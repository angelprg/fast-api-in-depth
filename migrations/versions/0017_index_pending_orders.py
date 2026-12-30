"""Index pending orders

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-30 04:47:58.961937
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_index(
        "ix_orders_pending",
        "orders",
        ["created_at"],
        unique=False,
        postgresql_where=sa.text("status = 'pending'"),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_orders_pending",
        table_name="orders",
        postgresql_where=sa.text("status = 'pending'"),
    )
