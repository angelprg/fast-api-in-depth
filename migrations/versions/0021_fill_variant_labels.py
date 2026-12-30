"""Fill variant labels

The second step: the rows that existed before. This may take long, and disturbs nobody.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-30 07:30:00
"""

from uuid import UUID

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | None = None
depends_on: str | None = None

BATCH = 5000

NEXT_IDS = sa.text(
    "SELECT id FROM product_variants WHERE id > :last ORDER BY id LIMIT :batch"
)
FILL = sa.text(
    "UPDATE product_variants SET label = name WHERE id = ANY(:ids) AND label IS NULL"
)


def upgrade() -> None:
    # Outside of the usual transaction, each statement is saved at once. Otherwise, all
    # rows would stay locked until the last one is done.
    with op.get_context().autocommit_block():
        connection = op.get_bind()
        last = UUID(int=0)
        while ids := connection.scalars(NEXT_IDS, {"last": last, "batch": BATCH}).all():
            connection.execute(FILL, {"ids": ids})
            last = ids[-1]
    # Reads all rows, but others can read and write in the meantime.
    op.execute("ALTER TABLE product_variants VALIDATE CONSTRAINT label_not_null")


def downgrade() -> None:
    """There is nothing to undo. The labels disappear together with their column."""
