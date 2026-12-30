import logging
import re
import time
from http import HTTPStatus
from uuid import uuid7

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from shop.logs import set_context

logger = logging.getLogger(__name__)

HEADER = "X-Request-ID"
# Others can choose the id, so it must not contain a line break or a novel.
ACCEPTABLE = re.compile(r"[\w-]{1,64}", re.ASCII)


class RequestLog:
    """Gives each request an id, and logs one line when it is answered.

    This is a middleware in its original form: an ASGI application that calls another
    one. `BaseHTTPMiddleware` is easier to write, but runs the endpoint in a second
    task, and what that one does to context variables would not be visible here.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # The other types are WebSockets, and the start and the end of the application.
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Something in front of us, such as a proxy, may have chosen an id already.
        request_id = Headers(scope=scope).get(HEADER, "")
        if not ACCEPTABLE.fullmatch(request_id):
            request_id = uuid7().hex
        # Never reset. The server has started a task for this request, and still needs
        # the id if it has to log an error.
        set_context({"request_id": request_id})
        # If nothing is sent, something has gone wrong, and the server answers with 500.
        status = 500

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)[HEADER] = request_id
            await send(message)

        start = time.perf_counter()
        try:
            await self.app(scope, receive, send_with_id)
        finally:
            # Somebody asks this every few seconds. Only a bad answer is news.
            boring = scope["path"] == "/health/ready" and status == HTTPStatus.OK
            logger.log(
                logging.DEBUG if boring else logging.INFO,
                "%s %s",
                scope["method"],
                # Without the part after `?`, which may contain personal data.
                scope["path"],
                extra={
                    "status": status,
                    "duration_ms": round((time.perf_counter() - start) * 1000, 1),
                },
            )
