import asyncio
import signal
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from types import FrameType

# Sent by Docker and other tools, and by Ctrl+C.
STOP_SIGNALS = (signal.SIGTERM, signal.SIGINT)


@contextmanager
def when_asked_to_stop(callback: Callable[[], None]) -> Iterator[None]:
    """Call this function as soon as somebody asks the server to stop.

    The part of the lifespan after `yield` would be too late. Uvicorn only runs it when
    all connections are closed, and those that never end by themselves need to know that
    it is time to go.
    """
    # Python only allows this in the main thread. FastAPI's test client runs the
    # application in another one, and nobody will stop it with a signal there.
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    loop = asyncio.get_running_loop()
    before = {number: signal.getsignal(number) for number in STOP_SIGNALS}

    def handle(number: int, frame: FrameType | None) -> None:
        # Signals can arrive in the middle of anything. The event loop calls this later,
        # when it is safe.
        loop.call_soon_threadsafe(callback)
        handler = before[signal.Signals(number)]
        # What the server wanted to do itself, which is to stop.
        if callable(handler):
            handler(number, frame)

    # Without a server, such as in most tests, nobody handles the signals.
    replaced = [number for number, handler in before.items() if callable(handler)]
    for number in replaced:
        signal.signal(number, handle)
    try:
        yield
    finally:
        for number in replaced:
            signal.signal(number, before[number])
