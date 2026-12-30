from fastapi import APIRouter

router = APIRouter(tags=["health"])


# FastAPI runs a plain `def` endpoint in a worker thread. Step 11 explains when to
# write `async def` instead.
@router.get("/health")
def read_health() -> dict[str, str]:
    """Report that the process is running and can answer requests."""
    return {"status": "ok"}
