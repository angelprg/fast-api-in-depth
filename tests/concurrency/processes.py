"""Starts the application in processes of its own, which tests can then kill."""

import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager


def wait_for_port(port: int) -> None:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
        # With several processes, the port is reserved before anybody answers.
        except ConnectionRefusedError, TimeoutError:
            time.sleep(0.05)
        else:
            return
    raise TimeoutError(f"Nobody is listening on port {port}")


def free_port() -> int:
    with socket.create_server(("127.0.0.1", 0)) as server:
        port: int = server.getsockname()[1]
        return port


@contextmanager
def running(
    *command: str, environment: Mapping[str, str]
) -> Iterator[subprocess.Popen[bytes]]:
    """Run a Python module, and stop it at the end if the test has not done so."""
    process = subprocess.Popen(
        [sys.executable, "-m", *command], env=os.environ | environment
    )
    try:
        yield process
    finally:
        # Workers have child processes, which they only take along if asked politely.
        process.terminate()
        process.wait(timeout=15)


@contextmanager
def running_api(
    environment: Mapping[str, str],
) -> Iterator[tuple[subprocess.Popen[bytes], str]]:
    port = free_port()
    options = ["--factory", "shop.main:create_app", "--port", str(port)]
    with running("uvicorn", *options, environment=environment) as process:
        wait_for_port(port)
        yield process, f"http://127.0.0.1:{port}"


@contextmanager
def running_worker(environment: Mapping[str, str]) -> Iterator[subprocess.Popen[bytes]]:
    options = ["worker", "shop.jobs:create_broker", "--workers", "1"]
    with running("taskiq", *options, environment=environment) as process:
        yield process


@contextmanager
def running_scheduler(environment: Mapping[str, str]) -> Iterator[None]:
    options = ["scheduler", "shop.jobs:create_scheduler", "--update-interval", "1"]
    with running("taskiq", *options, environment=environment):
        yield


@contextmanager
def running_relay(environment: Mapping[str, str]) -> Iterator[None]:
    with running("shop.relay", environment=environment):
        yield
