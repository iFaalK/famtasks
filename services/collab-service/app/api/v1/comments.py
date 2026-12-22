import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.db import SessionDep
from app.schemas.collab import CommentCreate, CommentOut, CommentUpdate
from app.services import comments as comment_service
from famtasks_common.auth import MemberDep

router = APIRouter(prefix="/api/collab/comments", tags=["comments"])


@router.get("")
async def list_comments(
    task_id: Annotated[uuid.UUID, Query(alias="taskId")], member: MemberDep, session: SessionDep
) -> list[CommentOut]:
    """Comments of one task, oldest first: ?taskId=."""
    return await comment_service.list_comments(session, member, task_id)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_comment(data: CommentCreate, member: MemberDep, session: SessionDep) -> CommentOut:
    return await comment_service.create_comment(session, member, data)


@router.patch("/{comment_id}")
async def update_comment(
    comment_id: uuid.UUID, data: CommentUpdate, member: MemberDep, session: SessionDep
) -> CommentOut:
    return await comment_service.update_comment(session, member, comment_id, data.body)


@router.delete("/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(comment_id: uuid.UUID, member: MemberDep, session: SessionDep) -> None:
    await comment_service.delete_comment(session, member, comment_id)
