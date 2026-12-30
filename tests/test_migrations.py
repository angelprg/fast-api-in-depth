from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from conftest import alembic_config
from sqlalchemy import Connection, inspect
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from shop.models import Base


async def test_the_migrations_produce_exactly_the_tables_of_the_models(
    session: AsyncSession,
) -> None:
    def differences(connection: Connection) -> list[object]:
        context = MigrationContext.configure(connection)
        return list(compare_metadata(context, Base.metadata))

    assert await (await session.connection()).run_sync(differences) == []


async def test_all_migrations_can_be_undone_and_applied_again(
    engine: AsyncEngine,
) -> None:
    def down_and_up(connection: Connection) -> tuple[list[str], list[str]]:
        config = alembic_config(connection)
        command.downgrade(config, "base")
        after_down = inspect(connection).get_table_names()
        # Looking has started a transaction, and the migrations need their own.
        connection.rollback()
        command.upgrade(config, "head")
        return after_down, inspect(connection).get_table_names()

    # Not in a transaction that is undone, because some migrations save their progress.
    async with engine.connect() as connection:
        after_down, after_up = await connection.run_sync(down_and_up)

    assert after_down == ["alembic_version"]
    assert set(Base.metadata.tables) <= set(after_up)
