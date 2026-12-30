"""Proves that the fixtures in conftest.py keep tests apart."""

import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from shop.database import SessionDep


# The same test runs twice. The second run would fail if the first left its table
# behind. In PostgreSQL, even CREATE TABLE can be rolled back.
@pytest.mark.parametrize("run", [1, 2])
async def test_committed_changes_do_not_reach_the_next_test(
    session: AsyncSession, run: int
) -> None:
    await session.execute(text("CREATE TABLE note (body text)"))
    await session.execute(text("INSERT INTO note VALUES ('committed')"))
    await session.commit()

    assert await session.scalar(text("SELECT count(*) FROM note")) == 1


async def test_a_rollback_in_the_code_keeps_earlier_commits(
    session: AsyncSession,
) -> None:
    await session.execute(text("CREATE TABLE note (body text)"))
    await session.commit()
    await session.execute(text("INSERT INTO note VALUES ('discarded')"))
    await session.rollback()

    assert await session.scalar(text("SELECT count(*) FROM note")) == 0


async def test_the_app_and_the_test_see_the_same_data(
    app: FastAPI, client: AsyncClient, session: AsyncSession
) -> None:
    @app.get("/notes/count")
    async def count_notes(session: SessionDep) -> int:
        count: int = await session.scalar(text("SELECT count(*) FROM note"))
        return count

    await session.execute(text("CREATE TABLE note (body text)"))
    await session.execute(text("INSERT INTO note VALUES ('from the test')"))

    assert (await client.get("/notes/count")).json() == 1
