# A new subscription also needs a binding in infra/rabbitmq/definitions.json.

import uuid

from app.config import get_settings
from app.db import SessionLocal
from app.services import sync
from famtasks_common.events import EventEnvelope, EventType
from famtasks_common.messaging import EventConsumer

consumer = EventConsumer.from_settings(get_settings())

TASK_EVENTS = (
    EventType.TASK_CREATED,
    EventType.TASK_UPDATED,
    EventType.TASK_STATUS_CHANGED,
    EventType.TASK_DELETED,
)


def _family_id(event: EventEnvelope) -> uuid.UUID:
    if event.family_id is None:
        raise ValueError(f"{event.type} without family_id")
    return event.family_id


async def task_event(event: EventEnvelope) -> None:
    family_id = _family_id(event)
    async with SessionLocal() as session:
        if event.type == EventType.TASK_DELETED:
            await sync.delete_task(session, uuid.UUID(event.payload["task_id"]))
        else:
            await sync.save_task(session, family_id, event.payload)
        await session.commit()


for _event_type in TASK_EVENTS:
    consumer.on(_event_type)(task_event)


@consumer.on(EventType.FAMILY_MEMBER_JOINED)
async def member_joined(event: EventEnvelope) -> None:
    async with SessionLocal() as session:
        await sync.add_member(session, _family_id(event), uuid.UUID(event.payload["user_id"]))
        await session.commit()


@consumer.on(EventType.FAMILY_MEMBER_REMOVED)
async def member_removed(event: EventEnvelope) -> None:
    async with SessionLocal() as session:
        await sync.remove_member(session, _family_id(event), uuid.UUID(event.payload["user_id"]))
        await session.commit()
