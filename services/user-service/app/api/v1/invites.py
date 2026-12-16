from fastapi import APIRouter

from app.api.deps import CurrentUserDep
from app.config import SettingsDep
from app.db import SessionDep
from app.schemas.family import FamilyOut, FamilyWithToken
from app.services import auth as auth_service
from app.services import families as family_service

router = APIRouter(prefix="/api/users/invitations", tags=["invitations"])


@router.post("/{token}/accept")
async def accept_invitation(
    token: str, current: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> FamilyWithToken:
    user = await auth_service.get_user(session, current.id)
    family = await family_service.accept_invitation(session, user, token)
    return FamilyWithToken(
        family=FamilyOut.from_family(family),
        access_token=auth_service.create_user_access_token(user, settings),
    )
