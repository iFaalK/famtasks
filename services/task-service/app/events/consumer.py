"""Subscriptions of task-service. Queue bindings live in infra/rabbitmq/definitions.json."""

import uuid

from app.config import get_settings
from app.db import SessionLocal
from app.services import members
from famtasks_common.events import EventEnvelope, EventType
from famtasks_common.messaging import EventConsumer

_settings = get_settings()

consumer = EventConsumer(_settings.rabbitmq_url.get_secret_value(), _settings.rabbitmq_queue)


def _membership(event: EventEnvelope) -> tuple[uuid.UUID, uuid.UUID]:
    if event.family_id is None:
        raise ValueError(f"{event.type} without family_id")
    return event.family_id, uuid.UUID(event.payload["user_id"])


@consumer.on(EventType.FAMILY_MEMBER_JOINED)
async def member_joined(event: EventEnvelope) -> None:
    async with SessionLocal() as session:
        await members.add_member(session, *_membership(event))


@consumer.on(EventType.FAMILY_MEMBER_REMOVED)
async def member_removed(event: EventEnvelope) -> None:
    async with SessionLocal() as session:
        await members.remove_member(session, *_membership(event))
