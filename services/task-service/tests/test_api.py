import uuid

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from famtasks_common.auth import create_access_token

TASK = f"/api/tasks/{uuid.uuid4()}"
PROTECTED = [
    ("GET", "/api/tasks/labels"),
    ("POST", "/api/tasks/labels"),
    ("DELETE", f"/api/tasks/labels/{uuid.uuid4()}"),
    ("GET", "/api/tasks"),
    ("POST", "/api/tasks"),
    ("GET", TASK),
    ("PATCH", TASK),
    ("DELETE", TASK),
    ("PATCH", f"{TASK}/status"),
    ("POST", f"{TASK}/assign"),
    ("POST", f"{TASK}/complete"),
]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_endpoints_require_token_and_are_stubs(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path).status_code == 401
    token = create_access_token(uuid.uuid4(), get_settings())
    response = client.request(method, path, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 501
