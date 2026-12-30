import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from conftest import alembic_config, upgrade_to_latest
from fastapi import FastAPI
from httpx2 import AsyncClient
from sqlalchemy import URL, text
from sqlalchemy.ext.asyncio import AsyncEngine

from concurrency.waiting import until_somebody_waits_for_a_lock

ADD_COLOR = """
import sqlalchemy as sa
from alembic import op

revision = "add_color"
down_revision = "{latest}"


def upgrade() -> None:
    op.add_column("products", sa.Column("color", sa.String()))


def downgrade() -> None:
    op.drop_column("products", "color")
"""


@pytest.fixture
def new_migration(
    tmp_path: Path, test_database_url: URL, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Config]:
    """Alembic as on the command line, with one more migration than we really have."""
    url = test_database_url.render_as_string(hide_password=False)
    monkeypatch.setenv("SHOP_DATABASE_URL", url)
    config = Config(toml_file="pyproject.toml")
    latest = ScriptDirectory.from_config(config).get_current_head()
    (tmp_path / "add_color.py").write_text(ADD_COLOR.format(latest=latest))
    config.set_main_option("path_separator", "newline")
    folders = f"{Path('migrations/versions').resolve()}\n{tmp_path}"
    config.set_main_option("version_locations", folders)
    yield config
    command.downgrade(config, str(latest))


async def test_visitors_are_served_while_a_migration_waits(
    app: FastAPI, client: AsyncClient, engine: AsyncEngine, new_migration: Config
) -> None:
    async with engine.connect() as report:
        # A long report. It only reads, and disturbs nobody.
        await report.execute(text("SELECT count(*) FROM products"))
        migration = asyncio.create_task(
            asyncio.to_thread(command.upgrade, new_migration, "head")
        )
        try:
            await until_somebody_waits_for_a_lock(engine)
            async with asyncio.timeout(1):
                response = await client.get("/products")
        finally:
            await report.rollback()
            await migration

    assert response.status_code == 200


async def test_old_and_new_code_can_run_during_the_rename(engine: AsyncEngine) -> None:
    insert = (
        "INSERT INTO product_variants (id, product_id, sku, {column}, price_minor)"
        " VALUES (gen_random_uuid(), :product_id, :sku, 'Size M', 1999)"
    )
    async with engine.connect() as connection:
        await connection.run_sync(
            lambda each: command.downgrade(alembic_config(each), "0021")
        )
        async with connection.begin() as transaction:
            product_id = await connection.scalar(
                text(
                    "INSERT INTO products (id, name, slug, description, version)"
                    " VALUES (gen_random_uuid(), 'Shirt', 'shirt', '', 1) RETURNING id"
                )
            )
            for sku, column in {"FROM-OLD": "name", "FROM-NEW": "label"}.items():
                parameters = {"product_id": product_id, "sku": sku}
                await connection.execute(text(insert.format(column=column)), parameters)
            # Somebody still uses the old name for a change.
            await connection.execute(
                text("UPDATE product_variants SET name = 'M' WHERE sku = 'FROM-NEW'")
            )
            rows = await connection.execute(
                text("SELECT sku, name, label FROM product_variants ORDER BY sku")
            )
            assert [tuple(row) for row in rows] == [
                ("FROM-NEW", "M", "M"),
                ("FROM-OLD", "Size M", "Size M"),
            ]
            await transaction.rollback()
        await connection.run_sync(upgrade_to_latest)
