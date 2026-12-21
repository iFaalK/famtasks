"""Family, membership and invitation rules.

Roles are checked against the database, not the token: a token issued before a role change
keeps the old ``role`` claim until it expires. Admins cannot change their own role or remove
themselves, so a family always keeps at least one admin.
"""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.events.publisher import publisher
from app.models import Family, FamilyMember, Invitation, Role, User
from app.security import hash_token, new_token
from famtasks_common.errors import ConflictError, ForbiddenError, NotFoundError
from famtasks_common.events import EventType

INVITATION_TTL = timedelta(hours=48)


async def _publish_joined(member: FamilyMember) -> None:
    await publisher.publish_event(
        EventType.FAMILY_MEMBER_JOINED,
        member.family_id,
        {"user_id": member.user_id, "display_name": member.user.display_name, "role": member.role},
    )


async def _membership(session: AsyncSession, user_id: uuid.UUID) -> FamilyMember:
    membership = await session.get(FamilyMember, user_id)
    if membership is None:
        raise NotFoundError("You are not in a family")
    return membership


async def _admin_membership(session: AsyncSession, user_id: uuid.UUID) -> FamilyMember:
    membership = await _membership(session, user_id)
    if membership.role != Role.ADMIN:
        raise ForbiddenError("Only family admins can do this")
    return membership


async def _other_member(
    session: AsyncSession, admin: FamilyMember, user_id: uuid.UUID, action: str
) -> FamilyMember:
    if user_id == admin.user_id:
        raise ForbiddenError(f"You cannot {action} yourself")
    member = await session.get(FamilyMember, user_id)
    if member is None or member.family_id != admin.family_id:
        raise NotFoundError("Member not found")
    return member


async def _commit_joining(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:  # joined another family in a parallel request
        await session.rollback()
        raise ConflictError("You are already in a family") from exc


async def create_family(session: AsyncSession, user: User, name: str) -> Family:
    if user.membership is not None:
        raise ConflictError("You are already in a family")
    family = Family(name=name, created_by=user.id)
    member = FamilyMember(user=user, family=family, role=Role.ADMIN)
    session.add(member)
    await _commit_joining(session)
    await publisher.publish_event(
        EventType.FAMILY_CREATED, family.id, {"name": family.name, "created_by": user.id}
    )
    # Consumers build the member list from family.member_joined alone.
    await _publish_joined(member)
    return family


async def get_family(session: AsyncSession, user_id: uuid.UUID) -> Family:
    membership = await _membership(session, user_id)
    family = await session.get(Family, membership.family_id)
    assert family is not None  # guaranteed by the foreign key
    return family


async def create_invitation(session: AsyncSession, user_id: uuid.UUID) -> tuple[str, datetime]:
    admin = await _admin_membership(session, user_id)
    token = new_token()
    expires_at = datetime.now(UTC) + INVITATION_TTL
    session.add(
        Invitation(
            family_id=admin.family_id,
            token_hash=hash_token(token),
            created_by=user_id,
            expires_at=expires_at,
        )
    )
    await session.commit()
    return token, expires_at


async def accept_invitation(session: AsyncSession, user: User, token: str) -> Family:
    if user.membership is not None:
        raise ConflictError("You are already in a family")
    now = datetime.now(UTC)
    invitation = await session.scalar(
        select(Invitation)
        .where(
            Invitation.token_hash == hash_token(token),
            Invitation.used_at.is_(None),
            Invitation.expires_at > now,
        )
        .with_for_update()
    )
    if invitation is None:
        raise NotFoundError("Invitation is invalid or expired")
    family = await session.get(Family, invitation.family_id)
    assert family is not None  # guaranteed by the foreign key
    invitation.used_at = now
    member = FamilyMember(user=user, family=family, role=Role.MEMBER)
    session.add(member)
    await _commit_joining(session)
    await _publish_joined(member)
    return family


async def change_member_role(
    session: AsyncSession, actor_id: uuid.UUID, user_id: uuid.UUID, role: Role
) -> None:
    admin = await _admin_membership(session, actor_id)
    member = await _other_member(session, admin, user_id, "change the role of")
    member.role = role
    await session.commit()
    await publisher.publish_event(
        EventType.FAMILY_MEMBER_ROLE_CHANGED, member.family_id, {"user_id": user_id, "role": role}
    )


async def remove_member(session: AsyncSession, actor_id: uuid.UUID, user_id: uuid.UUID) -> None:
    admin = await _admin_membership(session, actor_id)
    member = await _other_member(session, admin, user_id, "remove")
    await session.delete(member)
    await session.commit()
    await publisher.publish_event(
        EventType.FAMILY_MEMBER_REMOVED, member.family_id, {"user_id": user_id}
    )
