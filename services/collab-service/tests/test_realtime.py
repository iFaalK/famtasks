import uuid
from typing import Any

from fastapi.testclient import TestClient

from app.config import get_settings
from app.realtime import Hub
from famtasks_common.auth import create_access_token

FAMILY = uuid.uuid4()
ALICE_ID, BOB_ID = uuid.uuid4(), uuid.uuid4()


class FakeSocket:
    def __init__(self, broken: bool = False) -> None:
        self.messages: list[dict[str, Any]] = []
        self.broken = broken

    async def send_json(self, message: dict[str, Any]) -> None:
        if self.broken:
            raise RuntimeError("connection closed")
        self.messages.append(message)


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


def token(user_id: uuid.UUID) -> str:
    return create_access_token(user_id, get_settings(), familyId=str(FAMILY), role="member")


def test_websocket_presence(client: TestClient) -> None:
    with client.websocket_connect(f"/ws?token={token(ALICE_ID)}") as alice:
        assert alice.receive_json() == {"type": "presence", "data": [str(ALICE_ID)]}
        assert alice.receive_json() == {"type": "ping", "data": None}
        alice.send_json({"type": "pong"})

        with client.websocket_connect(f"/ws?token={token(BOB_ID)}") as bob:
            both = sorted([str(ALICE_ID), str(BOB_ID)])
            assert bob.receive_json() == {"type": "presence", "data": both}
            assert alice.receive_json() == {"type": "presence", "data": both}

        assert alice.receive_json() == {"type": "presence", "data": [str(ALICE_ID)]}
