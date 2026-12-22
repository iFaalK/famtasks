from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Protocol

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from famtasks_common.errors import ForbiddenError, UnauthorizedError
from famtasks_common.settings import BaseServiceSettings

ACCESS_TOKEN_TYPE = "access"


@dataclass(frozen=True, slots=True)
class CurrentUser:
    id: uuid.UUID
    claims: dict[str, Any]


# HS256 today; switching to RS256 means another verifier with the public key.
class TokenVerifier(Protocol):
    def verify(self, token: str) -> dict[str, Any]:
        """Return the claims or raise ``jwt.PyJWTError``."""
        ...


class SecretTokenVerifier:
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


@dataclass(frozen=True, slots=True)
class Member:
    user_id: uuid.UUID
    family_id: uuid.UUID
    is_admin: bool


def member_from_user(user: CurrentUser) -> Member:
    # user-service puts the family into the token, other services do not ask it.
    family_id = user.claims.get("familyId")
    if not family_id:
        raise ForbiddenError("Join a family first")
    return Member(
        user_id=user.id,
        family_id=uuid.UUID(family_id),
        is_admin=user.claims.get("role") == "admin",
    )


async def get_member(user: Annotated[CurrentUser, Depends(get_current_user)]) -> Member:
    return member_from_user(user)


MemberDep = Annotated[Member, Depends(get_member)]
