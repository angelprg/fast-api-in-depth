"""Add variant label

The first of three steps that rename `name` to `label`, while the shop is open. After
this one, both columns exist, and the database keeps them equal. So it does not matter
whether a process knows the old name or the new one.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-30 07:20:00
"""

from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | None = None
depends_on: str | None = None

KEEP_EQUAL = Path("migrations/keep_variant_names_equal.sql")
CREATE_TRIGGER = """
    CREATE TRIGGER keep_names_equal BEFORE INSERT OR UPDATE ON product_variants
    FOR EACH ROW EXECUTE FUNCTION keep_variant_names_equal()
"""


def upgrade() -> None:
    op.add_column("product_variants", sa.Column("label", sa.String()))
    op.execute(KEEP_EQUAL.read_text())
    op.execute(CREATE_TRIGGER)
    # Applies to new and changed rows from now on. `NOT VALID` skips the existing ones,
    # because reading all of them would take too long while the table is locked.
    op.execute(
        "ALTER TABLE product_variants"
        " ADD CONSTRAINT label_not_null NOT NULL label NOT VALID"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER keep_names_equal ON product_variants")
    op.execute("DROP FUNCTION keep_variant_names_equal")
    op.drop_column("product_variants", "label")
