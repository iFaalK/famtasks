import time
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.api.v1.auth import GOOGLE_COOKIE, REFRESH_COOKIE
from app.config import get_settings
from app.services import google
from app.services.google import GoogleAuthError, GoogleIdentity
from famtasks_common.events import EventEnvelope
from tests.test_auth import LOGIN, ME, REFRESH, claims, register

START = "/api/users/auth/google"
CALLBACK = "/api/users/auth/google/callback"
CLIENT_ID = "client-id.apps.googleusercontent.com"
IDENTITY = GoogleIdentity(sub="google-123", email="alice@example.com", name="Alice")


def frontend(path: str) -> str:
    return f"{get_settings().public_base_url}{path}"


@pytest.fixture
def configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "google_client_id", CLIENT_ID)


@pytest.fixture
def exchanged(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    """Google's side of the code exchange: records (code, verifier), returns IDENTITY."""
    calls: list[tuple[str, str]] = []

    async def fetch_identity(_settings: object, code: str, verifier: str) -> GoogleIdentity:
        calls.append((code, verifier))
        return IDENTITY

    monkeypatch.setattr(google, "fetch_identity", fetch_identity)
    return calls


def start(client: TestClient) -> dict[str, list[str]]:
    response = client.get(START, follow_redirects=False)
    assert response.status_code == 302
    return parse_qs(urlsplit(response.headers["location"]).query)


def sign_in(client: TestClient) -> str:
    state = start(client)["state"][0]
    response = client.get(
        CALLBACK, params={"code": "auth-code", "state": state}, follow_redirects=False
    )
    assert response.headers["location"] == frontend("/")
    return client.post(REFRESH).json()["accessToken"]


def test_code_challenge_matches_rfc_7636() -> None:
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert google.code_challenge(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_disabled_without_client_id(client: TestClient) -> None:
    response = client.get(START, follow_redirects=False)
    assert response.headers["location"] == frontend("/login?error=google")


def test_redirects_to_google_with_state_and_pkce(client: TestClient, configured: None) -> None:
    params = start(client)
    state, verifier = client.cookies[GOOGLE_COOKIE].split(".")

    assert params["client_id"] == [CLIENT_ID]
    assert params["redirect_uri"] == [get_settings().google_redirect_uri]
    assert params["scope"] == ["openid email profile"]
    assert params["state"] == [state]
    assert params["code_challenge"] == [google.code_challenge(verifier)]
    assert params["code_challenge_method"] == ["S256"]


def test_new_user_signs_in(
    db_client: TestClient,
    configured: None,
    exchanged: list[tuple[str, str]],
    events: list[EventEnvelope],
) -> None:
    token = sign_in(db_client)

    me = db_client.get(ME, headers={"Authorization": f"Bearer {token}"}).json()
    assert (me["email"], me["displayName"], me["familyId"]) == ("alice@example.com", "Alice", None)
    [(code, verifier)] = exchanged
    assert code == "auth-code" and verifier
    assert GOOGLE_COOKIE not in db_client.cookies
    assert [e.type for e in events] == ["user.registered"]

    assert claims(sign_in(db_client))["sub"] == me["id"]  # the same account next time
    assert len(events) == 1


def test_existing_account_is_linked_by_email(
    db_client: TestClient,
    configured: None,
    exchanged: list[tuple[str, str]],
    events: list[EventEnvelope],
) -> None:
    user = register(db_client)["user"]
    events.clear()

    assert claims(sign_in(db_client))["sub"] == user["id"]
    assert events == []
    login = db_client.post(LOGIN, json={"email": user["email"], "password": "correct-horse"})
    assert login.status_code == 200  # the password still works


@pytest.mark.parametrize(
    "params",
    [
        {"code": "auth-code", "state": "forged"},
        {"state": "any"},
        {"error": "access_denied"},  # the user cancelled on Google's page
    ],
)
def test_callback_without_valid_state_and_code_fails(
    db_client: TestClient, configured: None, exchanged: list, params: dict
) -> None:
    start(db_client)
    response = db_client.get(CALLBACK, params=params, follow_redirects=False)

    assert response.headers["location"] == frontend("/login?error=google")
    assert exchanged == []
    assert REFRESH_COOKIE not in db_client.cookies


def test_failed_exchange_redirects_to_login(
    db_client: TestClient, configured: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fetch_identity(*_: object) -> GoogleIdentity:
        raise GoogleAuthError("Code exchange failed")

    monkeypatch.setattr(google, "fetch_identity", fetch_identity)
    state = start(db_client)["state"][0]
    response = db_client.get(
        CALLBACK, params={"code": "auth-code", "state": state}, follow_redirects=False
    )
    assert response.headers["location"] == frontend("/login?error=google")


@pytest.fixture(scope="module")
def google_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def google_jwks(monkeypatch: pytest.MonkeyPatch, google_key: rsa.RSAPrivateKey) -> None:
    def signing_key(_token: str) -> SimpleNamespace:
        return SimpleNamespace(key=google_key.public_key())

    monkeypatch.setattr(google._jwks, "get_signing_key_from_jwt", signing_key)


def id_token(key: rsa.RSAPrivateKey, **overrides: object) -> str:
    claims = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": "google-123",
        "email": "Alice@Example.com",
        "email_verified": True,
        "name": "Alice",
        "exp": int(time.time()) + 300,
        **overrides,
    }
    return jwt.encode(claims, key, algorithm="RS256")


async def test_id_token_gives_identity(
    configured: None, google_jwks: None, google_key: rsa.RSAPrivateKey
) -> None:
    identity = await google.verify_id_token(get_settings(), id_token(google_key))
    assert identity == IDENTITY


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "another-client"},
        {"iss": "https://accounts.example.com"},
        {"exp": int(time.time()) - 60},
        {"email_verified": False},
    ],
)
async def test_id_token_is_checked(
    configured: None, google_jwks: None, google_key: rsa.RSAPrivateKey, overrides: dict
) -> None:
    with pytest.raises(GoogleAuthError):
        await google.verify_id_token(get_settings(), id_token(google_key, **overrides))


async def test_id_token_signed_by_another_key_is_rejected(
    configured: None, google_jwks: None
) -> None:
    forged = id_token(rsa.generate_private_key(public_exponent=65537, key_size=2048))
    with pytest.raises(GoogleAuthError):
        await google.verify_id_token(get_settings(), forged)
