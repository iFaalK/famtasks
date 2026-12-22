import uuid
from typing import Any

from sqlalchemy import any_, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Activity, Comment, Task, User
from famtasks_common.auth import Member
from famtasks_common.events import EventEnvelope, EventType

# The gender of a user is unknown, hence the "(-ла)" forms common in Ukrainian interfaces.
JOINED = "приєднався(-лася) до сім'ї"
REMOVED = "більше не в сім'ї"
BECAME_ADMIN = "тепер адміністратор"
BECAME_MEMBER = "тепер учасник"
COMMENTED = "прокоментував(-ла) завдання"
TASK_ACTIONS = {
    EventType.TASK_CREATED: "створив(-ла) завдання",
    EventType.TASK_UPDATED: "оновив(-ла) завдання",
    EventType.TASK_STATUS_CHANGED: "змінив(-ла) статус завдання",
    EventType.TASK_DELETED: "видалив(-ла) завдання",
}
COMPLETED = "виконав(-ла) завдання"


def private_to(visibility: str, *user_ids: uuid.UUID | None) -> list[uuid.UUID] | None:
    if visibility != "private":
        return None
    return [user_id for user_id in user_ids if user_id]


def _task_private_to(task: dict[str, Any]) -> list[uuid.UUID] | None:
    assignee = uuid.UUID(task["assignee_id"]) if task["assignee_id"] else None
    return private_to(task["visibility"], uuid.UUID(task["created_by"]), assignee)


async def _name(session: AsyncSession, user_id: uuid.UUID) -> str | None:
    return await session.scalar(select(User.display_name).where(User.id == user_id))


async def record(
    session: AsyncSession,
    event: EventEnvelope,
    *,
    actor_id: uuid.UUID,
    action: str,
    task: dict[str, Any] | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    statement = insert(Activity).values(
        event_id=event.event_id,
        family_id=event.family_id,
        actor_id=actor_id,
        actor_name=await _name(session, actor_id),
        action=action,
        task_id=uuid.UUID(task["task_id"]) if task else None,
        task_title=task["title"] if task else None,
        details={"event": event.type, **(details or {})},
        private_to=_task_private_to(task) if task else None,
        occurred_at=event.occurred_at,
    )
    await session.execute(statement.on_conflict_do_nothing(index_elements=[Activity.event_id]))


async def record_task_event(session: AsyncSession, event: EventEnvelope) -> None:
    payload = event.payload
    action = TASK_ACTIONS[EventType(event.type)]
    details: dict[str, Any] = {}
    if event.type == EventType.TASK_UPDATED:
        details["changes"] = payload["changes"]
    elif event.type == EventType.TASK_STATUS_CHANGED:
        details = {"from": payload["previous_status"], "to": payload["status"]}
        if payload["status"] == "done":
            action = COMPLETED
    await record(
        session,
        event,
        actor_id=uuid.UUID(payload["actor_id"]),
        action=action,
        task=payload,
        details=details,
    )


async def record_comment(session: AsyncSession, comment: Comment, task: Task) -> None:
    session.add(
        Activity(
            event_id=comment.id,  # written once, by the request that creates the comment
            family_id=comment.family_id,
            actor_id=comment.author_id,
            actor_name=await _name(session, comment.author_id),
            action=COMMENTED,
            task_id=task.id,
            task_title=task.title,
            details={"event": EventType.COMMENT_CREATED, "comment_id": str(comment.id)},
            private_to=private_to(task.visibility, task.created_by, task.assignee_id),
            occurred_at=comment.created_at,
        )
    )


async def list_activity(
    session: AsyncSession, member: Member, page: int, limit: int
) -> tuple[list[Activity], int]:
    conditions = [
        Activity.family_id == member.family_id,
        or_(Activity.private_to.is_(None), member.user_id == any_(Activity.private_to)),
    ]
    total = await session.scalar(select(func.count()).select_from(Activity).where(*conditions))
    entries = await session.scalars(
        select(Activity)
        .where(*conditions)
        .order_by(Activity.occurred_at.desc(), Activity.id)
        .offset((page - 1) * limit)
        .limit(limit)
    )
    return list(entries), total or 0
