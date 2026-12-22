import logging
import uuid
from collections.abc import Iterator

import pytest
from fastapi import APIRouter, Depends
from fastapi.testclient import TestClient

from famtasks_common import (
    BaseServiceSettings,
    CurrentUser,
    NotImplementedYetError,
    create_app,
    get_current_user,
)
from famtasks_common.auth import create_access_token
from famtasks_common.logs import configure_logging

settings = BaseServiceSettings(service_name="test-service", jwt_secret="test-secret-" + "x" * 32)


async def failing_check() -> None:
    raise ConnectionError("down")


@pytest.fixture
def client() -> Iterator[TestClient]:
    router = APIRouter(prefix="/api/test")

    @router.get("/me")
    async def me(user: CurrentUser = Depends(get_current_user)) -> dict[str, str]:
        return {"id": str(user.id)}

    @router.get("/todo")
    async def todo() -> None:
        raise NotImplementedYetError()

    @router.get("/items/{item_id}")
    async def item(item_id: int) -> dict[str, int]:
        return {"id": item_id}

    app = create_app(settings, api_prefix="/api/test", routers=[router])
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.parametrize("path", ["/health", "/api/test/health", "/ready", "/api/test/ready"])
def test_health_and_ready_at_root_and_prefix(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 200


def test_ready_returns_503_when_a_check_fails() -> None:
    app = create_app(settings, api_prefix="/api/x", readiness_checks={"db": failing_check})
    response = TestClient(app).get("/ready")
    assert response.status_code == 503
    assert response.json()["checks"] == {"db": "error: ConnectionError"}


def test_request_id_is_generated_and_echoed(client: TestClient) -> None:
    assert client.get("/health").headers["X-Request-ID"]
    assert (
        client.get("/health", headers={"X-Request-ID": "abc-123"}).headers["X-Request-ID"]
        == "abc-123"
    )


def test_errors_use_common_format(client: TestClient) -> None:
    assert client.get("/api/test/todo").json() == {
        "error": {"code": "not_implemented", "message": "Not implemented yet"}
    }
    assert client.get("/nope").json()["error"]["code"] == "not_found"
    response = client.get("/api/test/items/abc")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_auth_requires_valid_token(client: TestClient) -> None:
    assert client.get("/api/test/me").status_code == 401
    bad = client.get("/api/test/me", headers={"Authorization": "Bearer nope"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "unauthorized"

    user_id = uuid.uuid4()
    token = create_access_token(user_id, settings)
    ok = client.get("/api/test/me", headers={"Authorization": f"Bearer {token}"})
    assert ok.json() == {"id": str(user_id)}


def test_metrics_exposed(client: TestClient) -> None:
    client.get("/api/test/todo")
    assert "http_requests_total" in client.get("/metrics").text


def test_ical_token_is_not_logged(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level("INFO", logger="famtasks.access"):
        client.get("/api/calendar/ical/secret-token.ics")
    access = [r.getMessage() for r in caplog.records if r.name == "famtasks.access"]
    assert access == ["GET /api/calendar/ical/*** 404"]


def test_only_one_access_log() -> None:
    configure_logging("test-service")
    assert not logging.getLogger("uvicorn.access").hasHandlers()
    assert logging.getLogger("uvicorn.error").hasHandlers()
