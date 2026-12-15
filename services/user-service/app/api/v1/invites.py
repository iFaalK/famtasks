from fastapi import APIRouter, Depends

from famtasks_common import NotImplementedYetError, get_current_user

router = APIRouter(
    prefix="/api/users/invitations", tags=["invitations"], dependencies=[Depends(get_current_user)]
)


@router.post("/{token}/accept")
async def accept_invitation(token: str) -> None:
    raise NotImplementedYetError()
