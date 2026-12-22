# Protocol agreed with the frontend: JSON {"type", "data"}; the server pings every
# PING_INTERVAL and closes the connection if no pong came back before the next ping.
# Every connect and disconnect sends the family {"type": "presence", "data": [user ids]}.

import asyncio
import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from starlette.websockets import WebSocketDisconnected

from app.realtime import hub
from famtasks_common.auth import authenticate_token, member_from_user
from famtasks_common.errors import ForbiddenError, UnauthorizedError

PING_INTERVAL = 25.0

logger = logging.getLogger(__name__)
router = APIRouter(tags=["realtime"])


@router.websocket("/ws")
async def realtime(websocket: WebSocket, token: str = "") -> None:
    try:
        user = authenticate_token(token, websocket.app.state.token_verifier)
        member = member_from_user(user)
    except (UnauthorizedError, ForbiddenError):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    if hub.is_removed(member.family_id, member.user_id, user.claims.get("iat", 0)):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    log_extra = {"user_id": str(member.user_id), "family_id": str(member.family_id)}
    logger.info("WebSocket connected", extra=log_extra)
    await hub.connect(member.family_id, member.user_id, websocket)
    try:
        while await _ping_and_wait_for_pong(websocket):
            pass
        await websocket.close(code=status.WS_1001_GOING_AWAY)
    # WebSocketDisconnected: the hub closed the socket (the user was removed from the family).
    except (WebSocketDisconnect, WebSocketDisconnected):
        pass
    finally:
        await hub.disconnect(member.family_id, websocket)
    logger.info("WebSocket disconnected", extra=log_extra)


async def _ping_and_wait_for_pong(websocket: WebSocket) -> bool:
    """True if a pong came before the next ping is due."""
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
