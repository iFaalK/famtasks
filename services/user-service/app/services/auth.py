"""Accounts and tokens. Routes stay thin: they call these functions and set the cookie."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.events.publisher import publisher
from app.models import RefreshToken, User
from app.schemas.auth import RegisterRequest
from app.security import DUMMY_PASSWORD_HASH, hash_password, hash_token, new_token, verify_password
from app.services.google import GoogleIdentity
from famtasks_common.auth import create_access_token
from famtasks_common.errors import ConflictError, UnauthorizedError
from famtasks_common.events import EventType


async def register(session: AsyncSession, data: RegisterRequest) -> User:
    if await session.scalar(select(User.id).where(User.email == data.email)):
        raise ConflictError("Email is already registered")
    user = User(
        email=data.email,
        display_name=data.display_name,
        password_hash=await hash_password(data.password),
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError as exc:  # lost a race with a parallel registration
        await session.rollback()
        raise ConflictError("Email is already registered") from exc
    await session.refresh(user)
    await _publish_registered(user)
    return user


async def _publish_registered(user: User) -> None:
    await publisher.publish_event(
        EventType.USER_REGISTERED, None, {"user_id": user.id, "display_name": user.display_name}
    )


async def google_user(session: AsyncSession, identity: GoogleIdentity) -> User:
    user = await session.scalar(select(User).where(User.google_sub == identity.sub))
    if user is not None:
        return user

    # Google has verified the email, so an account registered with it is linked, not duplicated.
    user = await session.scalar(select(User).where(User.email == identity.email))
    if user is not None:
        user.google_sub = identity.sub
        await session.commit()
        return user

    user = User(email=identity.email, display_name=identity.name, google_sub=identity.sub)
    session.add(user)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError("Account is being created by another request") from exc
    await session.refresh(user)
    await _publish_registered(user)
    return user


async def authenticate(session: AsyncSession, email: str, password: str) -> User:
    user = await session.scalar(select(User).where(User.email == email))
    encoded = user.password_hash if user and user.password_hash else DUMMY_PASSWORD_HASH
    if not await verify_password(password, encoded) or user is None or not user.password_hash:
        raise UnauthorizedError("Invalid email or password")
    return user


async def get_user(session: AsyncSession, user_id: uuid.UUID) -> User:
    """The user behind a still-valid access token; gone only if the account was deleted."""
    user = await session.get(User, user_id)
    if user is None:
        raise UnauthorizedError("User no longer exists")
    return user


def create_user_access_token(user: User, settings: Settings) -> str:
    """Other services read ``familyId`` and ``role`` from the token, not from user-service."""
    membership = user.membership
    return create_access_token(
        user.id,
        settings,
        familyId=str(membership.family_id) if membership else None,
        role=membership.role if membership else None,
    )


async def issue_refresh_token(session: AsyncSession, user: User, settings: Settings) -> str:
    token = new_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=datetime.now(UTC) + timedelta(seconds=settings.jwt_refresh_ttl_seconds),
        )
    )
    await session.commit()
    return token


async def rotate_refresh_token(
    session: AsyncSession, token: str | None, settings: Settings
) -> tuple[User, str]:
    """Spend a refresh token and issue the next one; each token works once."""
    if not token:
        raise UnauthorizedError("No refresh token")
    stored = await session.scalar(
        select(RefreshToken)
        .where(
            RefreshToken.token_hash == hash_token(token),
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > datetime.now(UTC),
        )
        .with_for_update()
    )
    if stored is None:
        raise UnauthorizedError("Invalid or expired refresh token")
    user = await session.get(User, stored.user_id)
    if user is None:
        raise UnauthorizedError("Invalid or expired refresh token")
    stored.revoked_at = datetime.now(UTC)
    return user, await issue_refresh_token(session, user, settings)


async def revoke_refresh_token(session: AsyncSession, token: str | None) -> None:
    if not token:
        return
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(token), RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await session.commit()
