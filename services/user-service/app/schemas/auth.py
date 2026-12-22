import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, Field, StringConstraints

from app.models import Role, User
from famtasks_common.schemas import CamelModel


def _normalize_email(value: str) -> str:
    value = value.strip().lower()
    local, _, domain = value.partition("@")
    if not local or "." not in domain or " " in value:
        raise ValueError("invalid email address")
    return value


Email = Annotated[str, Field(max_length=320), AfterValidator(_normalize_email)]
Password = Annotated[str, Field(min_length=8, max_length=128)]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class RegisterRequest(CamelModel):
    email: Email
    password: Password
    display_name: DisplayName


class LoginRequest(CamelModel):
    email: Email
    # No minimum on login: a short password is just a wrong one. The cap keeps scrypt cheap.
    password: Annotated[str, Field(max_length=128)]


class UserOut(CamelModel):
    id: uuid.UUID
    email: str
    display_name: str
    family_id: uuid.UUID | None
    role: Role | None
    created_at: datetime

    @classmethod
    def from_user(cls, user: User) -> "UserOut":
        membership = user.membership
        return cls(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            family_id=membership.family_id if membership else None,
            role=Role(membership.role) if membership else None,
            created_at=user.created_at,
        )


class TokenResponse(CamelModel):
    access_token: str


class AuthResponse(TokenResponse):
    user: UserOut
