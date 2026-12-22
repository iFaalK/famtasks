"""RabbitMQ publisher and consumer (aio-pika).

Topology (exchange, queues, DLQ, bindings) is owned by infra/rabbitmq/definitions.json and
loaded by rabbitmq-init; here it is only looked up, never declared.

Consumer semantics: at-least-once. A message is acked after its handler succeeds. A failing
handler is retried in-process with backoff; after ``max_attempts`` the message is rejected
without requeue and RabbitMQ dead-letters it to ``<queue>.dlq``. Invalid messages go to the
DLQ at once. Events without a registered handler are acked and skipped. Handlers must be
idempotent: a message can be redelivered after a crash.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

import aio_pika
from aio_pika.abc import (
    AbstractExchange,
    AbstractIncomingMessage,
    AbstractQueue,
    AbstractRobustConnection,
)
from pydantic import ValidationError

from famtasks_common.events import EventEnvelope
from famtasks_common.logs import request_id_var

if TYPE_CHECKING:
    from famtasks_common.settings import BaseServiceSettings

logger = logging.getLogger(__name__)

EventHandler = Callable[[EventEnvelope], Awaitable[None]]


class EventPublisher:
    def __init__(self, url: str, exchange: str, *, producer: str) -> None:
        self._url = url
        self._exchange_name = exchange
        self._producer = producer
        self._connection: AbstractRobustConnection | None = None
        self._exchange: AbstractExchange | None = None

    @classmethod
    def from_settings(cls, settings: BaseServiceSettings) -> EventPublisher:
        return cls(
            settings.rabbitmq_url.get_secret_value(),
            settings.rabbitmq_exchange,
            producer=settings.service_name,
        )

    @property
    def is_connected(self) -> bool:
        return self._connection is not None and not self._connection.is_closed

    async def connect(self) -> None:
        self._connection = await aio_pika.connect_robust(self._url)
        channel = await self._connection.channel(publisher_confirms=True)
        self._exchange = await channel.get_exchange(self._exchange_name, ensure=True)

    async def close(self) -> None:
        if self._connection is not None:
            await self._connection.close()

    async def publish(self, event: EventEnvelope) -> None:
        if self._exchange is None:
            raise RuntimeError("EventPublisher.connect() was not called")
        headers = {"x-request-id": rid} if (rid := request_id_var.get()) else {}
        message = aio_pika.Message(
            event.to_bytes(),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=str(event.event_id),
            type=event.type,
            app_id=event.producer,
            headers=headers,
        )
        await self._exchange.publish(message, routing_key=event.type, mandatory=False)

    async def publish_event(
        self, event_type: str, family_id: uuid.UUID | None, payload: dict[str, Any]
    ) -> None:
        # Called after commit: the change is saved, so a broker failure is only logged (no outbox).
        event = EventEnvelope(
            type=event_type, producer=self._producer, family_id=family_id, payload=payload
        )
        try:
            await self.publish(event)
        except Exception:
            logger.exception(
                "Event not published",
                extra={"event_type": event_type, "event_id": str(event.event_id)},
            )


class EventConsumer:
    def __init__(
        self,
        url: str,
        queue: str,
        *,
        prefetch: int = 10,
        max_attempts: int = 3,
        retry_delay: float = 1.0,
    ) -> None:
        self._url = url
        self._queue_name = queue
        self._prefetch = prefetch
        self._max_attempts = max_attempts
        self._retry_delay = retry_delay
        self._handlers: dict[str, EventHandler] = {}
        self._connection: AbstractRobustConnection | None = None
        self._queue: AbstractQueue | None = None
        self._consumer_tag: str | None = None

    @classmethod
    def from_settings(cls, settings: BaseServiceSettings) -> EventConsumer:
        if not settings.rabbitmq_queue:
            raise ValueError(f"{settings.service_name} has no RABBITMQ_QUEUE to consume from")
        return cls(settings.rabbitmq_url.get_secret_value(), settings.rabbitmq_queue)

    @property
    def is_connected(self) -> bool:
        return self._connection is not None and not self._connection.is_closed

    def on(self, event_type: str) -> Callable[[EventHandler], EventHandler]:
        """Register a handler: ``@consumer.on("task.created")``."""

        def register(handler: EventHandler) -> EventHandler:
            self._handlers[event_type] = handler
            return handler

        return register

    async def start(self) -> None:
        self._connection = await aio_pika.connect_robust(self._url)
        channel = await self._connection.channel()
        await channel.set_qos(prefetch_count=self._prefetch)
        self._queue = await channel.get_queue(self._queue_name, ensure=True)
        self._consumer_tag = await self._queue.consume(self.handle_message)
        logger.info("Consuming from %s", self._queue_name)

    async def stop(self) -> None:
        if self._queue is not None and self._consumer_tag is not None:
            await self._queue.cancel(self._consumer_tag)
        if self._connection is not None:
            await self._connection.close()

    async def handle_message(self, message: AbstractIncomingMessage) -> None:
        token = request_id_var.set(_header(message, "x-request-id"))
        try:
            await self._process(message)
        finally:
            request_id_var.reset(token)

    async def _process(self, message: AbstractIncomingMessage) -> None:
        try:
            event = EventEnvelope.from_bytes(message.body)
        except ValidationError:
            logger.error("Invalid event, sending to DLQ", extra={"message_id": message.message_id})
            await message.reject(requeue=False)
            return

        handler = self._handlers.get(event.type)
        if handler is None:
            await message.ack()
            return

        log_extra = {"event_id": str(event.event_id), "event_type": event.type}
        for attempt in range(1, self._max_attempts + 1):
            try:
                await handler(event)
            except Exception:
                logger.exception("Handler failed (attempt %d)", attempt, extra=log_extra)
                if attempt < self._max_attempts:
                    await asyncio.sleep(self._retry_delay * 2 ** (attempt - 1))
            else:
                await message.ack()
                return

        logger.error("Giving up, sending to DLQ", extra=log_extra)
        await message.reject(requeue=False)


def _header(message: AbstractIncomingMessage, name: str) -> str | None:
    value = (message.headers or {}).get(name)
    if isinstance(value, bytes):
        return value.decode()
    return value if isinstance(value, str) else None
