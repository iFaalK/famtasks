import asyncio
import logging
import uuid
from collections import defaultdict
from collections.abc import Collection
from typing import Any

from fastapi import WebSocket, status
from pydantic.alias_generators import to_camel

logger = logging.getLogger(__name__)


def camel(payload: dict[str, Any]) -> dict[str, Any]:
    return {to_camel(name): value for name, value in payload.items()}


class Hub:
    # Connections live in this process, so collab runs as a single replica: a second one would
    # get only part of the events from the shared queue.
    def __init__(self) -> None:
        self._families: dict[uuid.UUID, dict[WebSocket, uuid.UUID]] = defaultdict(dict)
        # (family, user) -> when the user was removed. An access token issued before that still
        # names the family until it expires, so it must not open a connection again.
        self._removed: dict[tuple[uuid.UUID, uuid.UUID], float] = {}

    def is_removed(self, family_id: uuid.UUID, user_id: uuid.UUID, issued_at: float) -> bool:
        removed_at = self._removed.get((family_id, user_id))
        return removed_at is not None and issued_at <= removed_at

    async def remove_member(
        self, family_id: uuid.UUID, user_id: uuid.UUID, removed_at: float
    ) -> None:
        self._removed[(family_id, user_id)] = removed_at
        connections = self._families.get(family_id, {})
        kicked = [websocket for websocket, uid in connections.items() if uid == user_id]
        for websocket in kicked:
            del connections[websocket]
        if not connections:
            self._families.pop(family_id, None)
        await asyncio.gather(
            *(websocket.close(code=status.WS_1008_POLICY_VIOLATION) for websocket in kicked),
            return_exceptions=True,
        )
        if kicked:
            await self.send(family_id, "presence", self.online(family_id))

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
