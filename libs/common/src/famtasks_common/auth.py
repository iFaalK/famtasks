"""JWT authentication: ``get_current_user`` dependency for HTTP routes and
``authenticate_token`` for WebSockets (token in the query string).

HS256 today. Verification goes through the ``TokenVerifier`` protocol, so switching to RS256
means adding a verifier that holds the public key; routes and dependencies stay the same.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from famtasks_common.errors import UnauthorizedError
from famtasks_common.settings import BaseServiceSettings

ACCESS_TOKEN_TYPE = "access"


@dataclass(frozen=True, slots=True)
class CurrentUser:
    id: uuid.UUID
    claims: dict[str, Any]


class TokenVerifier(Protocol):
    def verify(self, token: str) -> dict[str, Any]:
        """Return the claims or raise ``jwt.PyJWTError``."""
        ...


class SecretTokenVerifier:
    """HS* verification with a shared secret."""

    def __init__(self, secret: str, algorithm: str = "HS256") -> None:
        self._secret = secret
        self._algorithm = algorithm

    def verify(self, token: str) -> dict[str, Any]:
        return jwt.decode(
            token, self._secret, algorithms=[self._algorithm], options={"require": ["exp", "sub"]}
        )


def verifier_from_settings(settings: BaseServiceSettings) -> TokenVerifier:
    return SecretTokenVerifier(settings.jwt_secret.get_secret_value(), settings.jwt_algorithm)


def create_access_token(
    user_id: uuid.UUID, settings: BaseServiceSettings, **extra_claims: Any
) -> str:
    """Issue an access token (user-service; also handy in tests)."""
    now = datetime.now(UTC)
    claims = {
        **extra_claims,
        "sub": str(user_id),
        "type": ACCESS_TOKEN_TYPE,
        "iat": now,
        "exp": now + timedelta(seconds=settings.jwt_ttl_seconds),
    }
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), settings.jwt_algorithm)


def authenticate_token(token: str, verifier: TokenVerifier) -> CurrentUser:
    try:
        claims = verifier.verify(token)
        if claims.get("type", ACCESS_TOKEN_TYPE) != ACCESS_TOKEN_TYPE:
            raise UnauthorizedError("Not an access token")
        return CurrentUser(id=uuid.UUID(claims["sub"]), claims=claims)
    except (jwt.PyJWTError, ValueError) as exc:
        raise UnauthorizedError("Invalid or expired token") from exc


_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> CurrentUser:
    if credentials is None:
        raise UnauthorizedError()
    return authenticate_token(credentials.credentials, request.app.state.token_verifier)
