"""add user roles

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-30 00:31:13.009369
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "role",
            sa.Enum(
                "customer",
                "staff",
                name="role",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="customer",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "role")
