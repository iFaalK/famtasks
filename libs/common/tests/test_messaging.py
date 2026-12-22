import logging
import uuid
from typing import Any

import pytest

from famtasks_common.events import EventEnvelope, EventType
from famtasks_common.messaging import EventConsumer, EventPublisher
from famtasks_common.settings import BaseServiceSettings


class FakeMessage:
    def __init__(self, body: bytes) -> None:
        self.body = body
        self.headers: dict[str, Any] = {}
        self.message_id = "m1"
        self.outcome: str | None = None

    async def ack(self) -> None:
        self.outcome = "ack"

    async def reject(self, requeue: bool = False) -> None:
        self.outcome = f"reject(requeue={requeue})"


def make_event() -> bytes:
    return EventEnvelope(type=EventType.TASK_CREATED, producer="task-service").to_bytes()


def make_consumer() -> EventConsumer:
    return EventConsumer("amqp://unused", "test.events", max_attempts=3, retry_delay=0)


async def test_acks_after_handler_succeeds() -> None:
    consumer = make_consumer()
    seen: list[str] = []

    @consumer.on("task.created")
    async def handle(event: EventEnvelope) -> None:
        seen.append(event.type)

    message = FakeMessage(make_event())
    await consumer.handle_message(message)  # type: ignore[arg-type]
    assert seen == ["task.created"]
    assert message.outcome == "ack"


async def test_retries_then_dead_letters() -> None:
    consumer = make_consumer()
    calls = 0

    @consumer.on("task.created")
    async def handle(event: EventEnvelope) -> None:
        nonlocal calls
        calls += 1
        raise RuntimeError("boom")

    message = FakeMessage(make_event())
    await consumer.handle_message(message)  # type: ignore[arg-type]
    assert calls == 3
    assert message.outcome == "reject(requeue=False)"


async def test_invalid_message_goes_to_dlq_and_unknown_type_is_acked() -> None:
    consumer = make_consumer()

    invalid = FakeMessage(b"not json")
    await consumer.handle_message(invalid)  # type: ignore[arg-type]
    assert invalid.outcome == "reject(requeue=False)"

    unhandled = FakeMessage(make_event())
    await consumer.handle_message(unhandled)  # type: ignore[arg-type]
    assert unhandled.outcome == "ack"


async def test_publish_event_builds_envelope(monkeypatch: pytest.MonkeyPatch) -> None:
    publisher = EventPublisher("amqp://unused", "test", producer="task-service")
    sent: list[EventEnvelope] = []

    async def publish(event: EventEnvelope) -> None:
        sent.append(event)

    monkeypatch.setattr(publisher, "publish", publish)
    family_id = uuid.uuid4()
    await publisher.publish_event(EventType.TASK_DELETED, family_id, {"task_id": "t1"})

    [event] = sent
    assert (event.type, event.producer, event.family_id) == (
        "task.deleted",
        "task-service",
        family_id,
    )
    assert event.payload == {"task_id": "t1"}


async def test_publish_event_only_logs_broker_errors(caplog: pytest.LogCaptureFixture) -> None:
    publisher = EventPublisher("amqp://unused", "test", producer="task-service")
    with caplog.at_level(logging.ERROR):
        await publisher.publish_event(EventType.TASK_DELETED, None, {})  # never connected
    assert "Event not published" in caplog.text


def test_from_settings() -> None:
    settings = BaseServiceSettings(
        jwt_secret="x" * 32, service_name="task-service", rabbitmq_queue="task-service.events"
    )
    assert EventPublisher.from_settings(settings)._producer == "task-service"
    assert EventConsumer.from_settings(settings)._queue_name == "task-service.events"
    with pytest.raises(ValueError, match="no RABBITMQ_QUEUE"):
        EventConsumer.from_settings(settings.model_copy(update={"rabbitmq_queue": None}))
