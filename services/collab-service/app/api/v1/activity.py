from fastapi import APIRouter, Depends

from famtasks_common import NotImplementedYetError, get_current_user

router = APIRouter(
    prefix="/api/collab/activity", tags=["activity"], dependencies=[Depends(get_current_user)]
)


@router.get("")
async def list_activity() -> None:
    """Family activity feed, paginated: ?page=."""
    raise NotImplementedYetError()
