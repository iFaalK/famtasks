import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize("path", ["/health", "/api/calendar/health"])
def test_health(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "calendar-service"}


def test_ready_reports_unavailable_dependencies(client: TestClient) -> None:
    response = client.get("/ready")
    assert response.status_code == 503
    assert set(response.json()["checks"]) == {"database", "rabbitmq", "consumer"}
