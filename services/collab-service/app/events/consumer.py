# A new subscription also needs a binding in infra/rabbitmq/definitions.json.

import uuid

from app.config import get_settings
from app.db import SessionLocal
from app.services import activity, sync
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
    payload = event.payload
    async with SessionLocal() as session:
        if event.type == EventType.TASK_DELETED:
            await sync.delete_task(session, uuid.UUID(payload["task_id"]))
        else:
            await sync.save_task(session, _family_id(event), payload)
        # actor_id is null when task-service changed the task itself: nothing to show.
        if payload["actor_id"]:
            await activity.record_task_event(session, event)
        await session.commit()


for _event_type in TASK_EVENTS:
    consumer.on(_event_type)(task_event)


@consumer.on(EventType.FAMILY_MEMBER_JOINED)
async def member_joined(event: EventEnvelope) -> None:
    _family_id(event)
    user_id = uuid.UUID(event.payload["user_id"])
    async with SessionLocal() as session:
        await sync.save_user(session, user_id, event.payload["display_name"])
        await activity.record(session, event, actor_id=user_id, action=activity.JOINED)
        await session.commit()


@consumer.on(EventType.FAMILY_MEMBER_REMOVED)
async def member_removed(event: EventEnvelope) -> None:
    _family_id(event)
    async with SessionLocal() as session:
        user_id = uuid.UUID(event.payload["user_id"])
        await activity.record(session, event, actor_id=user_id, action=activity.REMOVED)
        await session.commit()


@consumer.on(EventType.FAMILY_MEMBER_ROLE_CHANGED)
async def member_role_changed(event: EventEnvelope) -> None:
    _family_id(event)
    role = event.payload["role"]
    action = activity.BECAME_ADMIN if role == "admin" else activity.BECAME_MEMBER
    async with SessionLocal() as session:
        user_id = uuid.UUID(event.payload["user_id"])
        await activity.record(session, event, actor_id=user_id, action=action)
        await session.commit()
