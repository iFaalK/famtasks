import uuid

from fastapi import APIRouter, Depends

from famtasks_common import NotImplementedYetError, get_current_user

router = APIRouter(
    prefix="/api/collab/comments", tags=["comments"], dependencies=[Depends(get_current_user)]
)


@router.get("")
async def list_comments() -> None:
    """Comments of one task: ?taskId=."""
    raise NotImplementedYetError()


@router.post("")
async def create_comment() -> None:
    raise NotImplementedYetError()


@router.patch("/{comment_id}")
async def update_comment(comment_id: uuid.UUID) -> None:
    raise NotImplementedYetError()


@router.delete("/{comment_id}")
async def delete_comment(comment_id: uuid.UUID) -> None:
    raise NotImplementedYetError()
