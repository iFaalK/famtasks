from typing import Annotated

from fastapi import APIRouter, Depends

from app.db import SessionDep
from app.models import User
from app.schemas.auth import UserOut
from famtasks_common import CurrentUser, get_current_user
from famtasks_common.errors import UnauthorizedError

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me")
async def get_me(
    current: Annotated[CurrentUser, Depends(get_current_user)], session: SessionDep
) -> UserOut:
    user = await session.get(User, current.id)
    if user is None:
        raise UnauthorizedError("User no longer exists")
    return UserOut.from_user(user)
