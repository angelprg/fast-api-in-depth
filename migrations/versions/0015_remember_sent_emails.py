"""Remember sent emails

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-30 04:37:25.557778
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "sent_emails",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column(
            "recipient",
            sa.Enum("store", "customer", name="recipient", native_enum=False),
            nullable=False,
        ),
        sa.Column(
            "sent_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("order_id", "recipient", name=op.f("pk_sent_emails")),
    )


def downgrade() -> None:
    op.drop_table("sent_emails")
