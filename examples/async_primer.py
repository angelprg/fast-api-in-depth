"""Three ways to do two slow things.

Run it with `uv run python examples/async_primer.py`.

Each function writes what happens to `log`, so the order of events is visible.
"""

import asyncio
import time


async def fetch(name: str, log: list[str]) -> None:
    """Pretend to wait 0.2 seconds for another system, such as a database."""
    log.append(f"{name} starts")
    # `await` pauses this function and lets the event loop run something else.
    await asyncio.sleep(0.2)
    log.append(f"{name} ends")


async def fetch_blocking(name: str, log: list[str]) -> None:
    """The same wait, done wrong: `async` in the name, but it never lets go."""
    log.append(f"{name} starts")
    time.sleep(0.2)  # noqa: ASYNC251 - the mistake is the point of this example
    log.append(f"{name} ends")


async def one_after_another(log: list[str]) -> None:
    await fetch("A", log)
    await fetch("B", log)


async def at_the_same_time(log: list[str]) -> None:
    # A task group starts coroutines as tasks and waits for all of them at the end of
    # the block (Python 3.11). Step 44 looks at it in detail.
    async with asyncio.TaskGroup() as group:
        group.create_task(fetch("A", log))
        group.create_task(fetch("B", log))


async def at_the_same_time_but_blocking(log: list[str]) -> None:
    async with asyncio.TaskGroup() as group:
        group.create_task(fetch_blocking("A", log))
        group.create_task(fetch_blocking("B", log))


if __name__ == "__main__":
    for example in (one_after_another, at_the_same_time, at_the_same_time_but_blocking):
        log: list[str] = []
        start = time.perf_counter()
        # Calling an `async def` function only creates a coroutine object. `asyncio.run`
        # starts an event loop and runs the coroutine in it until it finishes.
        asyncio.run(example(log))
        seconds = time.perf_counter() - start
        print(f"{example.__name__}: {seconds:.1f} s: {', '.join(log)}")
