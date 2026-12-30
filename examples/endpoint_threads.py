"""Shows in which thread FastAPI runs `def` and `async def` endpoints."""

import threading

from fastapi import FastAPI

app = FastAPI()


@app.get("/async-def")
async def in_the_event_loop() -> int:
    return threading.get_ident()


@app.get("/def")
def in_a_worker_thread() -> int:
    return threading.get_ident()
