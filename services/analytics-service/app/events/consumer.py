"""Subscriptions of analytics-service. Queue bindings live in infra/rabbitmq/definitions.json."""

import logging

from app.config import get_settings
from famtasks_common.events import EventEnvelope, EventType
from famtasks_common.messaging import EventConsumer

logger = logging.getLogger(__name__)
_settings = get_settings()

consumer = EventConsumer(_settings.rabbitmq_url.get_secret_value(), _settings.rabbitmq_queue)

SUBSCRIBED_EVENTS = (
    EventType.TASK_CREATED,
    EventType.TASK_UPDATED,
    EventType.TASK_STATUS_CHANGED,
    EventType.TASK_DELETED,
    EventType.FAMILY_CREATED,
    EventType.FAMILY_MEMBER_JOINED,
    EventType.FAMILY_MEMBER_REMOVED,
    EventType.FAMILY_MEMBER_ROLE_CHANGED,
)


async def log_event(event: EventEnvelope) -> None:
    # Sprint 1: no business logic yet, the event is only acknowledged.
    logger.info("Event received", extra={"event_type": event.type, "event_id": str(event.event_id)})


for _event_type in SUBSCRIBED_EVENTS:
    consumer.on(_event_type)(log_event)
