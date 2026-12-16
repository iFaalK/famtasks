"""A user belongs to at most one family, addressed as ``me``."""

import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentUserDep
from app.config import SettingsDep
from app.db import SessionDep
from app.schemas.family import (
    ChangeRoleRequest,
    CreateFamilyRequest,
    FamilyOut,
    FamilyWithToken,
    InvitationOut,
)
from app.services import auth as auth_service
from app.services import families as family_service

router = APIRouter(prefix="/api/users/families", tags=["families"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_family(
    data: CreateFamilyRequest, current: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> FamilyWithToken:
    user = await auth_service.get_user(session, current.id)
    family = await family_service.create_family(session, user, data.name)
    return FamilyWithToken(
        family=FamilyOut.from_family(family),
        access_token=auth_service.create_user_access_token(user, settings),
    )


@router.get("/me")
async def get_my_family(current: CurrentUserDep, session: SessionDep) -> FamilyOut:
    return FamilyOut.from_family(await family_service.get_family(session, current.id))


@router.post("/me/invitations", status_code=status.HTTP_201_CREATED)
async def create_invitation(
    current: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> InvitationOut:
    token, expires_at = await family_service.create_invitation(session, current.id)
    return InvitationOut(
        token=token,
        invite_url=f"{settings.public_base_url.rstrip('/')}/invite/{token}",
        expires_at=expires_at,
    )


@router.patch("/me/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def change_member_role(
    user_id: uuid.UUID, data: ChangeRoleRequest, current: CurrentUserDep, session: SessionDep
) -> None:
    await family_service.change_member_role(session, current.id, user_id, data.role)


@router.delete("/me/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(user_id: uuid.UUID, current: CurrentUserDep, session: SessionDep) -> None:
    await family_service.remove_member(session, current.id, user_id)
