import logging

import pytest
from fastapi.testclient import TestClient

from app.events.publisher import publisher
from famtasks_common.events import EventEnvelope


def register(client: TestClient, name: str) -> tuple[str, dict[str, str]]:
    response = client.post(
        "/api/users/auth/register",
        json={"email": f"{name}@example.com", "password": "password-123", "displayName": name},
    )
    body = response.json()
    return body["user"]["id"], {"Authorization": f"Bearer {body['accessToken']}"}


def summary(events: list[EventEnvelope]) -> list[tuple[str, str | None, dict]]:
    return [
        (e.type, str(e.family_id) if e.family_id else None, e.model_dump(mode="json")["payload"])
        for e in events
    ]


def test_family_lifecycle_events(db_client: TestClient, events: list[EventEnvelope]) -> None:
    alice_id, alice = register(db_client, "alice")
    bob_id, bob = register(db_client, "bob")
    assert summary(events) == [
        ("user.registered", None, {"user_id": alice_id, "display_name": "alice"}),
        ("user.registered", None, {"user_id": bob_id, "display_name": "bob"}),
    ]
    events.clear()

    family = db_client.post("/api/users/families", json={"name": "Smiths"}, headers=alice).json()
    family_id, alice = family["family"]["id"], {"Authorization": f"Bearer {family['accessToken']}"}
    token = db_client.post("/api/users/families/me/invitations", headers=alice).json()["token"]
    db_client.post(f"/api/users/invitations/{token}/accept", headers=bob)
    member = f"/api/users/families/me/members/{bob_id}"
    db_client.patch(member, json={"role": "admin"}, headers=alice)
    db_client.delete(member, headers=alice)

    assert summary(events) == [
        ("family.created", family_id, {"name": "Smiths", "created_by": alice_id}),
        (
            "family.member_joined",
            family_id,
            {"user_id": alice_id, "display_name": "alice", "role": "admin"},
        ),
        (
            "family.member_joined",
            family_id,
            {"user_id": bob_id, "display_name": "bob", "role": "member"},
        ),
        ("family.member_role_changed", family_id, {"user_id": bob_id, "role": "admin"}),
        ("family.member_removed", family_id, {"user_id": bob_id}),
    ]
    assert {e.producer for e in events} == {"user-service"}


def test_failed_request_publishes_nothing(db_client: TestClient, events: list) -> None:
    _, alice = register(db_client, "alice")
    events.clear()
    db_client.post("/api/users/families/me/invitations", headers=alice)  # not in a family: 404
    assert events == []


def test_broker_failure_does_not_fail_the_request(
    db_client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    async def broken(event: EventEnvelope) -> None:
        raise ConnectionError("broker is down")

    monkeypatch.setattr(publisher, "publish", broken)
    with caplog.at_level(logging.ERROR):
        response = db_client.post(
            "/api/users/auth/register",
            json={"email": "a@example.com", "password": "password-123", "displayName": "A"},
        )
    assert response.status_code == 201
    assert "Event not published" in caplog.text
