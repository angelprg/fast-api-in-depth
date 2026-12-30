"""What happens to the other tasks when one fails: `gather` against `TaskGroup`.

Run it with `uv run python examples/task_groups.py`.
"""

import asyncio


async def work(name: str, seconds: float, log: list[str], *, fail: bool) -> None:
    try:
        await asyncio.sleep(seconds)
        if fail:
            raise ValueError(name)
        log.append(f"{name} finishes")
    except asyncio.CancelledError:
        log.append(f"{name} is cancelled")
        # Never keep this one. Whoever cancelled us waits for it.
        raise


async def with_gather(log: list[str]) -> None:
    try:
        await asyncio.gather(
            work("A", 0.01, log, fail=True), work("B", 0.03, log, fail=False)
        )
    except ValueError as error:
        log.append(f"we handle the error of {error}")
    # B is still running, although nobody waits for it any more.
    await asyncio.sleep(0.05)


async def with_task_group(log: list[str]) -> None:
    try:
        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(work("A", 0.01, log, fail=True))
            tasks.create_task(work("B", 0.03, log, fail=False))
    except* ValueError as group:
        names = ", ".join(str(error) for error in group.exceptions)
        log.append(f"we handle the error of {names}")


if __name__ == "__main__":
    for example in [with_gather, with_task_group]:
        log: list[str] = []
        asyncio.run(example(log))
        print(f"{example.__name__}:", *log, sep="\n  ")
