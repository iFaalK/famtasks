import asyncio
import logging
import uuid
from collections import defaultdict
from collections.abc import Collection
from typing import Any

from fastapi import WebSocket
from pydantic.alias_generators import to_camel

logger = logging.getLogger(__name__)


def camel(payload: dict[str, Any]) -> dict[str, Any]:
    return {to_camel(name): value for name, value in payload.items()}


class Hub:
    # Connections live in this process, so collab runs as a single replica: a second one would
    # get only part of the events from the shared queue.
    def __init__(self) -> None:
        self._families: dict[uuid.UUID, dict[WebSocket, uuid.UUID]] = defaultdict(dict)

    def online(self, family_id: uuid.UUID) -> list[str]:
        return sorted({str(user_id) for user_id in self._families.get(family_id, {}).values()})

    async def connect(self, family_id: uuid.UUID, user_id: uuid.UUID, websocket: WebSocket) -> None:
        self._families[family_id][websocket] = user_id
        await self.send(family_id, "presence", self.online(family_id))

    async def disconnect(self, family_id: uuid.UUID, websocket: WebSocket) -> None:
        connections = self._families.get(family_id, {})
        connections.pop(websocket, None)
        if not connections:
            self._families.pop(family_id, None)
        await self.send(family_id, "presence", self.online(family_id))

    async def send(
        self,
        family_id: uuid.UUID,
        message_type: str,
        data: Any,
        *,
        only: Collection[uuid.UUID] | None = None,
    ) -> None:
        """``only``: the users allowed to see it (a private task); None means the family."""
        message = {"type": message_type, "data": data}
        targets = [
            websocket
            for websocket, user_id in list(self._families.get(family_id, {}).items())
            if only is None or user_id in only
        ]
        results = await asyncio.gather(
            *(websocket.send_json(message) for websocket in targets), return_exceptions=True
        )
        # A broken connection is dropped by its own endpoint when the receive fails.
        for error in results:
            if isinstance(error, Exception):
                logger.debug("WebSocket send failed: %s", error)


hub = Hub()
