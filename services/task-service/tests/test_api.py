import uuid

import pytest
from fastapi.testclient import TestClient

from tests.conftest import auth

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
def test_endpoints_require_token(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path).status_code == 401


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_endpoints_require_family(client: TestClient, method: str, path: str) -> None:
    response = client.request(method, path, headers=auth(uuid.uuid4(), None))
    assert response.status_code == 403


def test_list_is_a_stub(client: TestClient) -> None:
    response = client.get("/api/tasks", headers=auth(uuid.uuid4(), uuid.uuid4()))
    assert response.status_code == 501
