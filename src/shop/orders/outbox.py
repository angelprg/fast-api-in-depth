"""Events on their way from the database to the queue.

They are saved in the same transaction as the order. So either both exist or neither.
"""

import logging
from collections.abc import Iterable

from pydantic import TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from shop.database import SessionFactory
from shop.orders.events import Event
from shop.orders.models import OutboxEntry
from shop.orders.ports import EventPublisher
from shop.telemetry import context_to_carry, continuing

logger = logging.getLogger(__name__)

# Pydantic without a model: turns events into JSON and back.
EVENTS: TypeAdapter[Event] = TypeAdapter(Event)


def save_events(session: AsyncSession, events: Iterable[Event]) -> None:
    session.add_all(
        OutboxEntry(
            event=EVENTS.dump_python(event, mode="json"),
            context=context_to_carry(),
        )
        for event in events
    )


async def age_of_oldest_event(session: AsyncSession) -> float:
    """Return seconds. If this grows, nobody is passing on the events."""
    # The clock of the database, because it has also written `created_at`.
    age = func.extract("epoch", func.now() - func.min(OutboxEntry.created_at))
    return float(await session.scalar(select(func.coalesce(age, 0))) or 0)


async def publish_saved_events(
    sessions: SessionFactory, publisher: EventPublisher, limit: int = 100
) -> int:
    """Pass on the oldest events, and return their number."""
    async with sessions() as session, session.begin():
        # Other relays skip the rows that this one has locked, instead of waiting.
        entries = await session.scalars(
            select(OutboxEntry)
            .order_by(OutboxEntry.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        count = 0
        for entry in entries.all():
            event = EVENTS.validate_python(entry.event)
            with continuing(entry.context, f"publish {event.kind}"):
                await publisher.publish(event)
            await session.delete(entry)
            count += 1
    # A crash before this point leaves the rows in place, and the events are published
    # again. The jobs can deal with that.
    return count
