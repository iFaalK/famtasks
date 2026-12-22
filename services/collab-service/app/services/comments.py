"""Comments: anyone who sees the task can read and add them, only the author edits,
the author or a family admin deletes. A task the caller cannot see answers 404."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.events.publisher import publisher
from app.models import Comment, Task, User
from app.realtime import hub
from app.schemas.collab import CommentCreate, CommentOut
from app.services import activity
from famtasks_common.auth import Member
from famtasks_common.errors import ForbiddenError, NotFoundError
from famtasks_common.events import EventType


def visible_to(member: Member) -> ColumnElement[bool]:
    return (Task.family_id == member.family_id) & or_(
        Task.visibility == "family",
        Task.created_by == member.user_id,
        Task.assignee_id == member.user_id,
    )


async def _visible_task(session: AsyncSession, member: Member, task_id: uuid.UUID) -> Task:
    task = await session.scalar(select(Task).where(Task.id == task_id, visible_to(member)))
    if task is None:
        raise NotFoundError("Task not found")
    return task


async def _visible_comment(
    session: AsyncSession, member: Member, comment_id: uuid.UUID
) -> tuple[Comment, Task]:
    row = (
        await session.execute(
            select(Comment, Task).join(Task).where(Comment.id == comment_id, visible_to(member))
        )
    ).first()
    if row is None:
        raise NotFoundError("Comment not found")
    comment, task = row
    return comment, task


async def _broadcast(message_type: str, task: Task, data: dict[str, Any]) -> None:
    only = activity.private_to(task.visibility, task.created_by, task.assignee_id)
    await hub.send(task.family_id, message_type, data, only=only)


def _json(comment: CommentOut) -> dict[str, Any]:
    return comment.model_dump(mode="json", by_alias=True)


async def _out(session: AsyncSession, comment: Comment) -> CommentOut:
    name = await session.scalar(select(User.display_name).where(User.id == comment.author_id))
    return CommentOut.model_validate(comment).model_copy(update={"author_name": name})


async def list_comments(
    session: AsyncSession, member: Member, task_id: uuid.UUID
) -> list[CommentOut]:
    await _visible_task(session, member, task_id)
    rows = await session.execute(
        select(Comment, User.display_name)
        .outerjoin(User, User.id == Comment.author_id)
        .where(Comment.task_id == task_id)
        .order_by(Comment.created_at, Comment.id)
    )
    return [
        CommentOut.model_validate(comment).model_copy(update={"author_name": name})
        for comment, name in rows
    ]


async def create_comment(session: AsyncSession, member: Member, data: CommentCreate) -> CommentOut:
    task = await _visible_task(session, member, data.task_id)
    comment = Comment(
        task_id=task.id, family_id=task.family_id, author_id=member.user_id, body=data.body
    )
    session.add(comment)
    await session.flush()  # created_at for the feed entry
    await activity.record_comment(session, comment, task)
    await session.commit()
    await publisher.publish_event(
        EventType.COMMENT_CREATED,
        comment.family_id,
        {"comment_id": comment.id, "task_id": task.id, "author_id": comment.author_id},
    )
    out = await _out(session, comment)
    await _broadcast("comment.added", task, _json(out))
    return out


async def update_comment(
    session: AsyncSession, member: Member, comment_id: uuid.UUID, body: str
) -> CommentOut:
    comment, task = await _visible_comment(session, member, comment_id)
    if comment.author_id != member.user_id:
        raise ForbiddenError("Only the author can edit a comment")
    comment.body = body
    comment.edited_at = datetime.now(UTC)
    await session.commit()
    out = await _out(session, comment)
    await _broadcast("comment.updated", task, _json(out))
    return out


async def delete_comment(session: AsyncSession, member: Member, comment_id: uuid.UUID) -> None:
    comment, task = await _visible_comment(session, member, comment_id)
    if not (member.is_admin or comment.author_id == member.user_id):
        raise ForbiddenError("Only the author or an admin can delete a comment")
    await session.delete(comment)
    await session.commit()
    await _broadcast("comment.deleted", task, {"id": str(comment.id), "taskId": str(task.id)})
