"""Realtime channel: ``/ws?token=<access JWT>``.

Messages are JSON ``{"type": ..., "data": ...}``. The server sends ``{"type": "ping"}`` every
``PING_INTERVAL`` seconds and closes the connection if no ``{"type": "pong"}`` came back before
the next ping. Broadcasting family events comes with the business logic.
"""

import asyncio
import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from famtasks_common.auth import authenticate_token
from famtasks_common.errors import UnauthorizedError

PING_INTERVAL = 25.0

logger = logging.getLogger(__name__)
router = APIRouter(tags=["realtime"])


@router.websocket("/ws")
async def realtime(websocket: WebSocket, token: str = "") -> None:
    try:
        user = authenticate_token(token, websocket.app.state.token_verifier)
    except UnauthorizedError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    logger.info("WebSocket connected", extra={"user_id": str(user.id)})
    try:
        while await _ping_and_wait_for_pong(websocket):
            pass
        await websocket.close(code=status.WS_1001_GOING_AWAY)
    except WebSocketDisconnect:
        pass
    logger.info("WebSocket disconnected", extra={"user_id": str(user.id)})


async def _ping_and_wait_for_pong(websocket: WebSocket) -> bool:
    """Send a ping, read client messages until the next ping is due. True if a pong came."""
    await websocket.send_json({"type": "ping", "data": None})
    loop = asyncio.get_running_loop()
    deadline = loop.time() + PING_INTERVAL
    got_pong = False
    while (remaining := deadline - loop.time()) > 0:
        try:
            raw = await asyncio.wait_for(websocket.receive_text(), remaining)
        except TimeoutError:
            break
        try:
            message = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(message, dict) and message.get("type") == "pong":
            got_pong = True
    return got_pong
