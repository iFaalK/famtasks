import logging
import uuid
from typing import Any

from app.config import get_settings
from famtasks_common.events import EventEnvelope, EventType
from famtasks_common.messaging import EventPublisher

logger = logging.getLogger(__name__)
_settings = get_settings()

publisher = EventPublisher(_settings.rabbitmq_url.get_secret_value(), _settings.rabbitmq_exchange)


async def publish_event(
    event_type: EventType, family_id: uuid.UUID | None, payload: dict[str, Any]
) -> None:
    # Called after commit: the change is saved, so a broker failure is only logged (no outbox).
    event = EventEnvelope(
        type=event_type, producer=_settings.service_name, family_id=family_id, payload=payload
    )
    try:
        await publisher.publish(event)
    except Exception:
        logger.exception(
            "Event not published", extra={"event_type": event_type, "event_id": str(event.event_id)}
        )
