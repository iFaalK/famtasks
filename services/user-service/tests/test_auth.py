import jwt
from fastapi.testclient import TestClient

from app.api.v1.auth import REFRESH_COOKIE
from app.config import get_settings

REGISTER = "/api/users/auth/register"
LOGIN = "/api/users/auth/login"
REFRESH = "/api/users/auth/refresh"
LOGOUT = "/api/users/auth/logout"
ME = "/api/users/me"

ALICE = {"email": " Alice@Example.com ", "password": "correct-horse", "displayName": " Alice "}


def register(client: TestClient, **overrides: str) -> dict:
    response = client.post(REGISTER, json={**ALICE, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def claims(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret.get_secret_value(), algorithms=["HS256"])


def test_register_returns_token_user_and_cookie(db_client: TestClient) -> None:
    body = register(db_client)

    user = body["user"]
    assert user["email"] == "alice@example.com"
    assert user["displayName"] == "Alice"
    assert user["familyId"] is None and user["role"] is None
    assert {"id", "createdAt"} <= user.keys()

    token_claims = claims(body["accessToken"])
    assert token_claims["sub"] == user["id"]
    assert token_claims["familyId"] is None and token_claims["role"] is None

    cookie = db_client.cookies.jar
    assert any(c.name == REFRESH_COOKIE and c.path == "/api/users/auth" for c in cookie)


def test_register_rejects_duplicate_email(db_client: TestClient) -> None:
    register(db_client)
    response = db_client.post(REGISTER, json={**ALICE, "email": "alice@EXAMPLE.com"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_register_validates_input(db_client: TestClient) -> None:
    for bad in ({"email": "not-an-email"}, {"password": "short"}, {"displayName": "   "}):
        response = db_client.post(REGISTER, json={**ALICE, **bad})
        assert response.status_code == 422, bad
        assert response.json()["error"]["code"] == "validation_error"


def test_login(db_client: TestClient) -> None:
    user_id = register(db_client)["user"]["id"]
    db_client.cookies.clear()

    response = db_client.post(
        LOGIN, json={"email": "ALICE@example.com", "password": "correct-horse"}
    )
    assert response.status_code == 200
    assert response.json()["user"]["id"] == user_id
    assert REFRESH_COOKIE in response.cookies


def test_login_rejects_bad_credentials(db_client: TestClient) -> None:
    register(db_client)
    for email, password in (("alice@example.com", "wrong-password"), ("bob@example.com", "x")):
        response = db_client.post(LOGIN, json={"email": email, "password": password})
        assert response.status_code == 401
        assert response.json()["error"]["message"] == "Invalid email or password"


def test_me(db_client: TestClient) -> None:
    body = register(db_client)
    response = db_client.get(ME, headers={"Authorization": f"Bearer {body['accessToken']}"})
    assert response.status_code == 200
    assert response.json() == body["user"]


def test_refresh_rotates_the_token(db_client: TestClient) -> None:
    register(db_client)
    old = db_client.cookies[REFRESH_COOKIE]

    response = db_client.post(REFRESH)
    assert response.status_code == 200
    assert claims(response.json()["accessToken"])["type"] == "access"
    new = db_client.cookies[REFRESH_COOKIE]
    assert new != old

    # The spent token no longer works.
    db_client.cookies.clear()
    db_client.cookies.set(REFRESH_COOKIE, old, path="/api/users/auth")
    assert db_client.post(REFRESH).status_code == 401


def test_refresh_without_cookie(db_client: TestClient) -> None:
    assert db_client.post(REFRESH).status_code == 401


def test_logout_revokes_the_refresh_token(db_client: TestClient) -> None:
    register(db_client)
    token = db_client.cookies[REFRESH_COOKIE]

    response = db_client.post(LOGOUT)
    assert response.status_code == 204
    assert REFRESH_COOKIE not in db_client.cookies

    db_client.cookies.set(REFRESH_COOKIE, token, path="/api/users/auth")
    assert db_client.post(REFRESH).status_code == 401
