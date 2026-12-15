"""A user belongs to at most one family, addressed as ``me``."""

import uuid

from fastapi import APIRouter, Depends

from famtasks_common import NotImplementedYetError, get_current_user

router = APIRouter(
    prefix="/api/users/families", tags=["families"], dependencies=[Depends(get_current_user)]
)


@router.post("")
async def create_family() -> None:
    raise NotImplementedYetError()


@router.get("/me")
async def get_my_family() -> None:
    raise NotImplementedYetError()


@router.post("/me/invitations")
async def create_invitation() -> None:
    raise NotImplementedYetError()


@router.patch("/me/members/{user_id}")
async def change_member_role(user_id: uuid.UUID) -> None:
    raise NotImplementedYetError()


@router.delete("/me/members/{user_id}")
async def remove_member(user_id: uuid.UUID) -> None:
    raise NotImplementedYetError()
