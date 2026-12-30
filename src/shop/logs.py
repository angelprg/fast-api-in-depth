"""How this application writes its log, and what it adds to each line.

The log goes to the terminal, never to a file. Whoever starts the process decides
where it is kept.
"""

import json
import logging
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from types import MappingProxyType

from opentelemetry import trace

from shop.config import Settings

# Like a global variable, but each request and each job sees its own value, although
# they share one thread. asyncio copies all context variables whenever a task starts.
_context: ContextVar[Mapping[str, str]] = ContextVar(
    # Read-only, because all tasks would share this one.
    "log_context",
    default=MappingProxyType({}),
)


def current_context() -> Mapping[str, str]:
    return _context.get()


def set_context(context: Mapping[str, str]) -> None:
    """For a task that does only one thing, such as answering a request."""
    _context.set(context)


@contextmanager
def log_context(context: Mapping[str, str]) -> Iterator[None]:
    """Add these values to everything that is logged inside of the block."""
    # A token remembers the value from before. `with token:` would do the same as the
    # `finally` below, but only since Python 3.14, and it is less obvious.
    token = _context.set({**_context.get(), **context})
    try:
        yield
    finally:
        _context.reset(token)


# What each record has. Everything else was added with `extra=`.
STANDARD_FIELDS = {*vars(logging.makeLogRecord({})), "message", "color_message"}


def fields(record: logging.LogRecord) -> dict[str, object]:
    extra = {
        name: value
        for name, value in vars(record).items()
        if name not in STANDARD_FIELDS
    }
    # Lets somebody jump from a line to the trace, and back.
    span = trace.get_current_span().get_span_context()
    ids = {"trace_id": trace.format_trace_id(span.trace_id)} if span.is_valid else {}
    return {**current_context(), **ids, **extra}


class JSONFormatter(logging.Formatter):
    """One JSON object in each line, for programs that search through logs."""

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            **fields(record),
        }
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        # `default=str` for UUIDs and everything else that JSON does not know.
        return json.dumps(entry, default=str, ensure_ascii=False)


class TextFormatter(logging.Formatter):
    """The same for people, in a terminal."""

    def formatMessage(self, record: logging.LogRecord) -> str:
        added = " ".join(f"{name}={value}" for name, value in fields(record).items())
        return f"{record.levelname:<8} {record.name}: {record.message}  {added}"


def configure_logging(settings: Settings) -> None:
    """Call this once per process, before it does anything."""
    handler = logging.StreamHandler()
    json_wanted = settings.log_format == "json"
    handler.setFormatter(JSONFormatter() if json_wanted else TextFormatter())
    # `force` replaces what somebody else has set up, such as Taskiq.
    logging.basicConfig(level=settings.log_level, handlers=[handler], force=True)
    # Uvicorn has set up its own loggers. Pass on what they say to our handler instead.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
    # We log each request ourselves, with more details.
    logging.getLogger("uvicorn.access").disabled = True
