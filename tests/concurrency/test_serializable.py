import asyncio

import pytest
from fastapi import FastAPI
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from shop.database import MAX_ATTEMPTS, run_serializable
from shop.errors import BusyError
from shop.users.models import User

FAIL = text("DO $$ BEGIN RAISE EXCEPTION 'no' USING ERRCODE = '40001'; END $$")


async def test_the_work_is_repeated_until_the_rule_holds(app: FastAPI) -> None:
    both_have_counted = asyncio.Barrier(2)
    attempts: list[str] = []

    async def add_first_user(session: AsyncSession, name: str) -> bool:
        """The rule: there is at most one user."""
        attempts.append(name)
        if await session.scalar(select(func.count()).select_from(User)):
            return False
        if len(attempts) <= 2:
            await both_have_counted.wait()
        session.add(User(email=f"{name}@example.com", password_hash="not a hash"))
        return True

    sessions = app.state.serializable_sessions
    results = await asyncio.gather(
        run_serializable(sessions, lambda session: add_first_user(session, "ana")),
        run_serializable(sessions, lambda session: add_first_user(session, "ben")),
    )

    assert sorted(results) == [False, True]
    assert len(attempts) == 3


async def test_it_gives_up_at_some_point(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    attempts = 0

    async def always_fail(session: AsyncSession) -> None:
        nonlocal attempts
        attempts += 1
        await session.execute(FAIL)

    monkeypatch.setattr("shop.database.random.uniform", lambda low, high: 0)
    with pytest.raises(BusyError):
        await run_serializable(app.state.serializable_sessions, always_fail)

    assert attempts == MAX_ATTEMPTS


async def test_other_errors_are_not_repeated(app: FastAPI) -> None:
    attempts = 0

    async def broken(session: AsyncSession) -> None:
        nonlocal attempts
        attempts += 1
        await session.execute(text("SELECT 1 / 0"))

    with pytest.raises(DBAPIError):
        await run_serializable(app.state.serializable_sessions, broken)

    assert attempts == 1
