"""Google sign-in: OAuth 2.0 code flow with PKCE, identity from the OpenID id_token."""

import asyncio
import base64
import hashlib
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
import jwt

from app.config import Settings

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")

# Caches Google's signing keys, fetches them again only for an unknown key id.
_jwks = jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs")


class GoogleAuthError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class GoogleIdentity:
    sub: str
    email: str
    name: str


def code_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def authorization_url(settings: Settings, state: str, verifier: str) -> str:
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": code_challenge(verifier),
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return f"{AUTH_URL}?{urlencode(params)}"


async def fetch_identity(settings: Settings, code: str, verifier: str) -> GoogleIdentity:
    data = {
        "code": code,
        "client_id": settings.google_client_id,
        "client_secret": settings.google_client_secret.get_secret_value(),
        "redirect_uri": settings.google_redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": verifier,
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(TOKEN_URL, data=data)
        response.raise_for_status()
        id_token = response.json()["id_token"]
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise GoogleAuthError("Code exchange failed") from exc
    return await verify_id_token(settings, id_token)


async def verify_id_token(settings: Settings, id_token: str) -> GoogleIdentity:
    try:
        # Blocking HTTP on a key cache miss: keep it off the event loop.
        key = await asyncio.to_thread(_jwks.get_signing_key_from_jwt, id_token)
        claims = jwt.decode(
            id_token,
            key.key,
            algorithms=["RS256"],
            audience=settings.google_client_id,
            issuer=ISSUERS,
        )
    except jwt.PyJWTError as exc:
        raise GoogleAuthError("Invalid id_token") from exc
    # Accounts are matched by email, so only an address Google has verified is trusted.
    if not claims.get("email_verified"):
        raise GoogleAuthError("Email is not verified by Google")
    email = claims["email"].strip().lower()
    name = (claims.get("name") or "").strip() or email.split("@")[0]
    return GoogleIdentity(sub=claims["sub"], email=email, name=name[:100])
