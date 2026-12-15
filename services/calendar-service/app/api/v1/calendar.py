from fastapi import APIRouter, Depends

from famtasks_common import NotImplementedYetError, get_current_user

router = APIRouter(
    prefix="/api/calendar", tags=["calendar"], dependencies=[Depends(get_current_user)]
)


@router.get("")
async def get_range() -> None:
    """Family events and task deadlines in ?from=&to=."""
    raise NotImplementedYetError()
