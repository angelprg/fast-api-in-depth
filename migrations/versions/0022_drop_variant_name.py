"""Drop variant name

The last step. Apply it when no process is left that knows the old name.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-30 07:40:00
"""

from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | None = None
depends_on: str | None = None

KEEP_EQUAL = Path("migrations/keep_variant_names_equal.sql")
CREATE_TRIGGER = """
    CREATE TRIGGER keep_names_equal BEFORE INSERT OR UPDATE ON product_variants
    FOR EACH ROW EXECUTE FUNCTION keep_variant_names_equal()
"""


def upgrade() -> None:
    op.execute("DROP TRIGGER keep_names_equal ON product_variants")
    op.execute("DROP FUNCTION keep_variant_names_equal")
    op.drop_column("product_variants", "name")


def downgrade() -> None:
    # Not for a busy shop, unlike the way up. It locks the table until all is copied.
    op.add_column("product_variants", sa.Column("name", sa.String()))
    op.execute("UPDATE product_variants SET name = label")
    op.alter_column("product_variants", "name", nullable=False)
    op.execute(KEEP_EQUAL.read_text())
    op.execute(CREATE_TRIGGER)
