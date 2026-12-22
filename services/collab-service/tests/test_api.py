import uuid

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.config import get_settings
from famtasks_common.auth import create_access_token

COMMENT = f"/api/collab/comments/{uuid.uuid4()}"
PROTECTED = [
    ("GET", "/api/collab/comments"),
    ("POST", "/api/collab/comments"),
    ("PATCH", COMMENT),
    ("DELETE", COMMENT),
    ("GET", "/api/collab/activity"),
]


def make_token() -> str:
    return create_access_token(uuid.uuid4(), get_settings())


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_endpoints_require_a_family_member(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path).status_code == 401
    response = client.request(method, path, headers={"Authorization": f"Bearer {make_token()}"})
    assert response.status_code == 403  # a token without a family


def test_websocket_rejects_missing_token(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect) as exc, client.websocket_connect("/ws"):
        pass
    assert exc.value.code == 1008


def test_websocket_rejects_user_without_family(client: TestClient) -> None:
    with (
        pytest.raises(WebSocketDisconnect) as exc,
        client.websocket_connect(f"/ws?token={make_token()}"),
    ):
        pass
    assert exc.value.code == 1008
