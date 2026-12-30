"""The other side: what a store would run to receive our webhooks.

Start it with `uvicorn --factory --app-dir examples webhook_receiver:create_receiver`.
It knows nothing about our code, only the secret.
"""

import base64
import hashlib
import hmac
import os
import time
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Request, status

TOLERANCE_IN_SECONDS = 5 * 60


def create_receiver(secret: str | None = None) -> FastAPI:
    key = base64.b64decode(
        (secret or os.environ["SHOP_WEBHOOK_SECRET"]).removeprefix("whsec_")
    )
    app = FastAPI()
    # A real system would use a table with a primary key instead.
    app.state.received = received = dict[str, bytes]()

    @app.post("/webhooks", status_code=status.HTTP_204_NO_CONTENT)
    async def receive(
        request: Request,
        webhook_id: Annotated[str, Header()],
        webhook_timestamp: Annotated[int, Header()],
        webhook_signature: Annotated[str, Header()],
    ) -> None:
        # The bytes as they arrived. Reading JSON and writing it again may change them.
        body = await request.body()
        content = f"{webhook_id}.{webhook_timestamp}.".encode() + body
        digest = hmac.digest(key, content, hashlib.sha256)
        expected = b"v1," + base64.b64encode(digest)
        # `==` stops at the first difference. The time it takes would tell an attacker
        # how much of a guess is right.
        if not hmac.compare_digest(expected, webhook_signature.encode()):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong signature")
        # Whoever has recorded an old message cannot send it again.
        if abs(time.time() - webhook_timestamp) > TOLERANCE_IN_SECONDS:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Too old")
        if webhook_id in received:
            print(f"Again: {webhook_id}", flush=True)
            return
        received[webhook_id] = body
        print(f"New: {body.decode()}", flush=True)

    return app
