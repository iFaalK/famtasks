import uuid

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from famtasks_common.auth import create_access_token

STUBS = [
    ("GET", "/api/users/auth/google"),
    ("GET", "/api/users/auth/google/callback"),
]
PROTECTED_STUBS = [
    ("POST", "/api/users/families"),
    ("GET", "/api/users/families/me"),
    ("POST", "/api/users/families/me/invitations"),
    ("PATCH", f"/api/users/families/me/members/{uuid.uuid4()}"),
    ("DELETE", f"/api/users/families/me/members/{uuid.uuid4()}"),
    ("POST", "/api/users/invitations/some-token/accept"),
]


@pytest.mark.parametrize(("method", "path"), STUBS)
def test_public_endpoints_are_stubs(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path).status_code == 501


@pytest.mark.parametrize(("method", "path"), [*PROTECTED_STUBS, ("GET", "/api/users/me")])
def test_protected_endpoints_require_token(client: TestClient, method: str, path: str) -> None:
    response = client.request(method, path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


@pytest.mark.parametrize(("method", "path"), PROTECTED_STUBS)
def test_protected_endpoints_are_stubs(client: TestClient, method: str, path: str) -> None:
    token = create_access_token(uuid.uuid4(), get_settings())
    response = client.request(method, path, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 501
