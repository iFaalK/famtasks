import uuid

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from famtasks_common.auth import create_access_token

EVENT = f"/api/calendar/events/{uuid.uuid4()}"
PROTECTED = [
    ("GET", "/api/calendar"),
    ("POST", "/api/calendar/events"),
    ("PATCH", EVENT),
    ("DELETE", EVENT),
    ("POST", "/api/calendar/ical-token"),
]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_endpoints_require_token_and_are_stubs(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path).status_code == 401
    token = create_access_token(uuid.uuid4(), get_settings())
    response = client.request(method, path, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 501


def test_ical_feed_is_public_and_empty(client: TestClient) -> None:
    response = client.get("/api/calendar/ical/some-token.ics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/calendar")
    assert response.text.startswith("BEGIN:VCALENDAR")
    assert "BEGIN:VEVENT" not in response.text
