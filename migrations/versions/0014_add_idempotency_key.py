"""add idempotency key

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-30 04:00:18.990210
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("idempotency_key", sa.String(), nullable=True))
    op.create_unique_constraint(
        op.f("uq_orders_user_id_idempotency_key"),
        "orders",
        ["user_id", "idempotency_key"],
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("uq_orders_user_id_idempotency_key"), "orders", type_="unique"
    )
    op.drop_column("orders", "idempotency_key")
