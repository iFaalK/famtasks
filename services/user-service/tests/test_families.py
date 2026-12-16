from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.services import families as family_service

FAMILIES = "/api/users/families"
MY_FAMILY = "/api/users/families/me"
INVITATIONS = "/api/users/families/me/invitations"


def accept_url(token: str) -> str:
    return f"/api/users/invitations/{token}/accept"


def member_url(user_id: str) -> str:
    return f"/api/users/families/me/members/{user_id}"


class Person:
    def __init__(self, client: TestClient, name: str) -> None:
        response = client.post(
            "/api/users/auth/register",
            json={"email": f"{name}@example.com", "password": "password-123", "displayName": name},
        )
        assert response.status_code == 201, response.text
        self.client = client
        self.id: str = response.json()["user"]["id"]
        self.token: str = response.json()["accessToken"]

    def request(self, method: str, path: str, json: object = None) -> httpx.Response:
        headers = {"Authorization": f"Bearer {self.token}"}
        return self.client.request(method, path, json=json, headers=headers)


def claims(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret.get_secret_value(), algorithms=["HS256"])


@pytest.fixture
def admin(db_client: TestClient) -> Person:
    person = Person(db_client, "alice")
    response = person.request("POST", FAMILIES, json={"name": " Smiths "})
    assert response.status_code == 201, response.text
    person.token = response.json()["accessToken"]
    return person


def join(admin: Person, name: str) -> Person:
    person = Person(admin.client, name)
    token = admin.request("POST", INVITATIONS).json()["token"]
    response = person.request("POST", accept_url(token))
    assert response.status_code == 200, response.text
    person.token = response.json()["accessToken"]
    return person


def test_create_family(db_client: TestClient) -> None:
    alice = Person(db_client, "alice")
    response = alice.request("POST", FAMILIES, json={"name": " Smiths "})
    assert response.status_code == 201

    body = response.json()
    family = body["family"]
    assert family["name"] == "Smiths"
    assert family["createdBy"] == alice.id
    assert [(m["userId"], m["role"]) for m in family["members"]] == [(alice.id, "admin")]
    assert {"displayName", "email", "joinedAt"} <= family["members"][0].keys()
    assert claims(body["accessToken"])["familyId"] == family["id"]
    assert claims(body["accessToken"])["role"] == "admin"


def test_create_family_twice(admin: Person) -> None:
    response = admin.request("POST", FAMILIES, json={"name": "Second"})
    assert response.status_code == 409


def test_get_my_family(admin: Person) -> None:
    response = admin.request("GET", MY_FAMILY)
    assert response.status_code == 200
    assert response.json()["name"] == "Smiths"

    me = admin.request("GET", "/api/users/me").json()
    assert me["familyId"] == response.json()["id"] and me["role"] == "admin"


def test_get_my_family_without_family(db_client: TestClient) -> None:
    assert Person(db_client, "bob").request("GET", MY_FAMILY).status_code == 404


def test_invitation_flow(admin: Person) -> None:
    response = admin.request("POST", INVITATIONS)
    assert response.status_code == 201
    invitation = response.json()
    assert invitation["inviteUrl"] == f"http://localhost/invite/{invitation['token']}"
    expires_at = datetime.fromisoformat(invitation["expiresAt"])
    assert timedelta(hours=47) < expires_at - datetime.now(UTC) <= timedelta(hours=48)

    bob = Person(admin.client, "bob")
    response = bob.request("POST", accept_url(invitation["token"]))
    assert response.status_code == 200
    body = response.json()
    assert [m["role"] for m in body["family"]["members"]] == ["admin", "member"]
    assert claims(body["accessToken"])["familyId"] == body["family"]["id"]
    assert claims(body["accessToken"])["role"] == "member"

    # One-time: a second person cannot reuse it.
    carol = Person(admin.client, "carol")
    assert carol.request("POST", accept_url(invitation["token"])).status_code == 404


def test_accept_invalid_or_expired_invitation(
    admin: Person, monkeypatch: pytest.MonkeyPatch
) -> None:
    bob = Person(admin.client, "bob")
    assert bob.request("POST", accept_url("no-such-token")).status_code == 404

    monkeypatch.setattr(family_service, "INVITATION_TTL", timedelta(seconds=-1))
    token = admin.request("POST", INVITATIONS).json()["token"]
    assert bob.request("POST", accept_url(token)).status_code == 404


def test_accept_when_already_in_a_family(admin: Person) -> None:
    token = admin.request("POST", INVITATIONS).json()["token"]
    assert admin.request("POST", accept_url(token)).status_code == 409


def test_only_admins_invite(admin: Person) -> None:
    bob = join(admin, "bob")
    assert bob.request("POST", INVITATIONS).status_code == 403


def test_change_role(admin: Person) -> None:
    bob = join(admin, "bob")
    response = admin.request("PATCH", member_url(bob.id), json={"role": "admin"})
    assert response.status_code == 204
    roles = {m["userId"]: m["role"] for m in admin.request("GET", MY_FAMILY).json()["members"]}
    assert roles[bob.id] == "admin"
    # The role is read from the database, so bob can invite with his old token.
    assert bob.request("POST", INVITATIONS).status_code == 201


def test_change_role_rules(admin: Person) -> None:
    bob = join(admin, "bob")
    outsider = Person(admin.client, "carol")
    assert admin.request("PATCH", member_url(admin.id), json={"role": "member"}).status_code == 403
    assert bob.request("PATCH", member_url(admin.id), json={"role": "member"}).status_code == 403
    assert (
        admin.request("PATCH", member_url(outsider.id), json={"role": "admin"}).status_code == 404
    )
    assert admin.request("PATCH", member_url(bob.id), json={"role": "owner"}).status_code == 422


def test_remove_member(admin: Person) -> None:
    bob = join(admin, "bob")
    assert bob.request("DELETE", member_url(admin.id)).status_code == 403
    assert admin.request("DELETE", member_url(admin.id)).status_code == 403

    assert admin.request("DELETE", member_url(bob.id)).status_code == 204
    members = admin.request("GET", MY_FAMILY).json()["members"]
    assert [m["userId"] for m in members] == [admin.id]
    assert bob.request("GET", "/api/users/me").json()["familyId"] is None
    assert admin.request("DELETE", member_url(bob.id)).status_code == 404
