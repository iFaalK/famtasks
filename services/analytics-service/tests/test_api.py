import uuid

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from famtasks_common.auth import create_access_token


@pytest.mark.parametrize("name", ["summary", "members", "trend", "report"])
def test_endpoints_require_token_and_are_stubs(client: TestClient, name: str) -> None:
    path = f"/api/analytics/{name}"
    assert client.get(path).status_code == 401
    token = create_access_token(uuid.uuid4(), get_settings())
    assert client.get(path, headers={"Authorization": f"Bearer {token}"}).status_code == 501
