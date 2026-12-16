from fastapi import APIRouter

from app.api.deps import CurrentUserDep
from app.db import SessionDep
from app.schemas.auth import UserOut
from app.services import auth as auth_service

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me")
async def get_me(current: CurrentUserDep, session: SessionDep) -> UserOut:
    return UserOut.from_user(await auth_service.get_user(session, current.id))
