import asyncio
import time
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import realtime
from app.config import get_settings
from app.realtime import Hub
from famtasks_common.auth import create_access_token

FAMILY = uuid.uuid4()
ALICE_ID, BOB_ID = uuid.uuid4(), uuid.uuid4()


class FakeSocket:
    def __init__(self, broken: bool = False) -> None:
        self.messages: list[dict[str, Any]] = []
        self.broken = broken
        self.close_code: int | None = None

    async def send_json(self, message: dict[str, Any]) -> None:
        if self.broken:
            raise RuntimeError("connection closed")
        self.messages.append(message)

    async def close(self, code: int) -> None:
        self.close_code = code


async def test_presence_on_connect_and_disconnect() -> None:
    hub, alice, bob = Hub(), FakeSocket(), FakeSocket()
    await hub.connect(FAMILY, ALICE_ID, alice)  # type: ignore[arg-type]
    await hub.connect(FAMILY, BOB_ID, bob)  # type: ignore[arg-type]
    await hub.disconnect(FAMILY, bob)  # type: ignore[arg-type]

    both = sorted([str(ALICE_ID), str(BOB_ID)])
    assert [m["data"] for m in alice.messages] == [[str(ALICE_ID)], both, [str(ALICE_ID)]]
    assert bob.messages == [{"type": "presence", "data": both}]
    assert alice.messages[0]["type"] == "presence"


async def test_send_respects_family_and_audience() -> None:
    hub, alice, bob, stranger = Hub(), FakeSocket(), FakeSocket(), FakeSocket()
    await hub.connect(FAMILY, ALICE_ID, alice)  # type: ignore[arg-type]
    await hub.connect(FAMILY, BOB_ID, bob)  # type: ignore[arg-type]
    await hub.connect(uuid.uuid4(), uuid.uuid4(), stranger)  # type: ignore[arg-type]
    for socket in (alice, bob, stranger):
        socket.messages.clear()

    await hub.send(FAMILY, "task.created", {"taskId": "1"})
    await hub.send(FAMILY, "task.updated", {"taskId": "2"}, only={ALICE_ID})

    assert [m["type"] for m in alice.messages] == ["task.created", "task.updated"]
    assert [m["type"] for m in bob.messages] == ["task.created"]
    assert stranger.messages == []


async def test_broken_connection_does_not_stop_the_others() -> None:
    hub, broken, alice = Hub(), FakeSocket(broken=True), FakeSocket()
    await hub.connect(FAMILY, BOB_ID, broken)  # type: ignore[arg-type]
    await hub.connect(FAMILY, ALICE_ID, alice)  # type: ignore[arg-type]
    await hub.send(FAMILY, "task.created", {})
    assert alice.messages[-1]["type"] == "task.created"


async def test_removed_member_is_disconnected() -> None:
    hub, alice, bob, bob_other_tab = Hub(), FakeSocket(), FakeSocket(), FakeSocket()
    for user_id, socket in ((ALICE_ID, alice), (BOB_ID, bob), (BOB_ID, bob_other_tab)):
        await hub.connect(FAMILY, user_id, socket)  # type: ignore[arg-type]
    alice.messages.clear()

    await hub.remove_member(FAMILY, BOB_ID, removed_at=100.0)

    assert bob.close_code == bob_other_tab.close_code == 1008
    assert alice.close_code is None
    assert alice.messages == [{"type": "presence", "data": [str(ALICE_ID)]}]
    await hub.send(FAMILY, "task.created", {})
    assert bob.messages[-1]["type"] == "presence"
    # A token issued before the removal still names the family; a later one is a new membership.
    assert hub.is_removed(FAMILY, BOB_ID, issued_at=100.0)
    assert not hub.is_removed(FAMILY, BOB_ID, issued_at=101.0)
    assert not hub.is_removed(uuid.uuid4(), BOB_ID, issued_at=100.0)


def token(user_id: uuid.UUID) -> str:
    return create_access_token(user_id, get_settings(), familyId=str(FAMILY), role="member")


# One connection only: TestClient runs each WebSocket on its own event loop, so a send from
# one connection to another is not delivered reliably. Hub tests above cover the fan-out.
def test_websocket_presence_and_ping(client: TestClient) -> None:
    with client.websocket_connect(f"/ws?token={token(ALICE_ID)}") as alice:
        assert alice.receive_json() == {"type": "presence", "data": [str(ALICE_ID)]}
        assert alice.receive_json() == {"type": "ping", "data": None}
        alice.send_json({"type": "pong"})


def test_websocket_rejects_a_token_issued_before_removal(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(realtime.hub, "_removed", {})
    old_token = token(BOB_ID)
    asyncio.run(realtime.hub.remove_member(FAMILY, BOB_ID, removed_at=time.time() + 1))

    with (
        pytest.raises(WebSocketDisconnect) as closed,
        client.websocket_connect(f"/ws?token={old_token}") as bob,
    ):
        bob.receive_json()
    assert closed.value.code == 1008
