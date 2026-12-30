"""Two questions about this process, for whoever is watching it."""

import asyncio
import logging
from http import HTTPStatus

from fastapi import APIRouter
from sqlalchemy import text

from shop.database import SessionsDep
from shop.errors import ShopError

# If a connection hangs, closing it takes SQLAlchemy up to two more seconds.
TIMEOUT_IN_SECONDS = 1

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health", tags=["health"])


class NotReadyError(ShopError):
    status = HTTPStatus.SERVICE_UNAVAILABLE


# FastAPI runs a plain `def` endpoint in a worker thread. Step 11 explains when to
# write `async def` instead.
@router.get("")
def read_health() -> dict[str, str]:
    """Is the process alive? If not, starting it again would help.

    This asks nobody else. If the database is down, a restart would not bring it back.
    """
    return {"status": "ok"}


@router.get("/ready")
async def read_readiness(sessions: SessionsDep) -> dict[str, str]:
    """Can the process do its work? If not, others should get the requests."""
    try:
        async with asyncio.timeout(TIMEOUT_IN_SECONDS), sessions() as session:
            await session.execute(text("SELECT 1"))
    # Whatever the reason is, the answer is the same.
    except Exception as error:
        logger.warning("Not ready", exc_info=True)
        raise NotReadyError("The database does not answer.") from error
    # Without Redis, everything important still works, so it is not a condition.
    return {"status": "ready"}
