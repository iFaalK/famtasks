"""Task rules.

Visibility: a family task is seen by the whole family, a private one only by its creator and
assignee; a task the caller cannot see answers 404. Changing a task (fields, status, assignee)
is allowed to family admins, the creator and the assignee; deleting to admins and the creator.

Optimistic locking: PATCH carries the ``version`` the client saw, a mismatch is 409. Every
change bumps the version (``version_id_col``), and a concurrent write that slips between the
read and the UPDATE also ends as 409.
"""

import re
import uuid
from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import ColumnElement, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from app.api.deps import Member
from app.events.publisher import publisher
from app.models import FamilyMember, Label, Task, TaskStatus, TaskVisibility
from app.schemas.tasks import TaskCreate, TaskQuery, TaskUpdate
from famtasks_common.errors import AppError, ConflictError, ForbiddenError, NotFoundError
from famtasks_common.events import EventType

# Compared before and after a change to decide which events to publish.
_TRACKED_FIELDS = ("title", "description", "priority", "due_at", "visibility", "assignee_id")


class UnknownLabelError(AppError):
    status_code, code, message = 422, "validation_error", "Unknown label"


class UnknownAssigneeError(AppError):
    status_code, code, message = 422, "validation_error", "Assignee is not a family member"


def visible_to(member: Member) -> ColumnElement[bool]:
    return (Task.family_id == member.family_id) & or_(
        Task.visibility == TaskVisibility.FAMILY,
        Task.created_by == member.user_id,
        Task.assignee_id == member.user_id,
    )


async def get_task(session: AsyncSession, member: Member, task_id: uuid.UUID) -> Task:
    task = await session.scalar(select(Task).where(Task.id == task_id, visible_to(member)))
    if task is None:
        raise NotFoundError("Task not found")
    return task


_PRIORITY_RANK = case({"low": 1, "medium": 2, "high": 3}, value=Task.priority)
_SORT_COLUMNS = {"due_at": Task.due_at, "created_at": Task.created_at, "priority": _PRIORITY_RANK}


def _prefix_tsquery(text: str) -> str | None:
    """``"buy mil"`` -> ``"buy:* & mil:*"``: every word, matched as a prefix (search as you
    type). Only word characters get through, so the query cannot break tsquery syntax."""
    words = re.findall(r"\w+", text)
    return " & ".join(f"{word}:*" for word in words) or None


def _day_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=UTC)


async def search_tasks(
    session: AsyncSession, member: Member, query: TaskQuery
) -> tuple[list[Task], int]:
    """Tasks visible to the member that match every given filter, one page of them."""
    conditions = [visible_to(member)]
    if tsquery := _prefix_tsquery(query.q):
        conditions.append(Task.search_vector.op("@@")(func.to_tsquery("simple", tsquery)))
    if query.status:
        conditions.append(Task.status == query.status)
    if query.priority:
        conditions.append(Task.priority == query.priority)
    if query.assignee:
        conditions.append(Task.assignee_id == query.assignee)
    if query.label:
        conditions.append(Task.labels.any(Label.id == query.label))
    if query.due_from:
        conditions.append(Task.due_at >= _day_start(query.due_from))
    if query.due_to:
        conditions.append(Task.due_at < _day_start(query.due_to + timedelta(days=1)))

    total = await session.scalar(select(func.count()).select_from(Task).where(*conditions))

    field, direction = query.sort.split(":")
    column = _SORT_COLUMNS[field]
    order = column.asc() if direction == "asc" else column.desc()
    tasks = await session.scalars(
        select(Task)
        .where(*conditions)
        # Tasks without a due date go last either way; id keeps pages stable.
        .order_by(order.nulls_last(), Task.id)
        .offset((query.page - 1) * query.limit)
        .limit(query.limit)
    )
    return list(tasks), total or 0


async def _task_to_change(session: AsyncSession, member: Member, task_id: uuid.UUID) -> Task:
    task = await get_task(session, member, task_id)
    if not (member.is_admin or member.user_id in (task.created_by, task.assignee_id)):
        raise ForbiddenError("Only an admin, the creator or the assignee can change this task")
    return task


async def _family_labels(
    session: AsyncSession, member: Member, label_ids: Iterable[uuid.UUID]
) -> list[Label]:
    wanted = set(label_ids)
    if not wanted:
        return []
    labels = list(
        await session.scalars(
            select(Label).where(Label.id.in_(wanted), Label.family_id == member.family_id)
        )
    )
    if len(labels) != len(wanted):
        raise UnknownLabelError()
    return labels


async def _check_assignee(
    session: AsyncSession, member: Member, assignee_id: uuid.UUID | None
) -> None:
    if assignee_id is None:
        return
    in_family = await session.scalar(
        select(FamilyMember.user_id).where(
            FamilyMember.user_id == assignee_id, FamilyMember.family_id == member.family_id
        )
    )
    if in_family is None:
        raise UnknownAssigneeError()


def _set_status(task: Task, status: TaskStatus) -> None:
    if task.status != status:
        task.status = status
        task.completed_at = datetime.now(UTC) if status == TaskStatus.DONE else None


def _state(task: Task) -> dict[str, Any]:
    state = {name: getattr(task, name) for name in _TRACKED_FIELDS}
    return state | {"label_ids": {label.id for label in task.labels}, "status": task.status}


async def _publish(
    event_type: EventType, task: Task, actor_id: uuid.UUID | None, **extra: Any
) -> None:
    payload = {
        "task_id": task.id,
        "title": task.title,
        "status": task.status,
        "priority": task.priority,
        "assignee_id": task.assignee_id,
        "due_at": task.due_at,
        "visibility": task.visibility,
        "created_by": task.created_by,
        "completed_at": task.completed_at,
        "version": task.version,
        "actor_id": actor_id,
        **extra,
    }
    await publisher.publish_event(event_type, task.family_id, payload)


async def _save(session: AsyncSession, member: Member, task: Task, before: dict[str, Any]) -> Task:
    # Touching updated_at makes every change an UPDATE of the row, so the version is bumped
    # even when only labels (another table) changed.
    task.updated_at = datetime.now(UTC)
    try:
        await session.commit()
    except StaleDataError as exc:
        await session.rollback()
        raise ConflictError("The task was changed by someone else") from exc

    after = _state(task)
    if changes := [name for name in after if name != "status" and after[name] != before[name]]:
        await _publish(EventType.TASK_UPDATED, task, member.user_id, changes=changes)
    if after["status"] != before["status"]:
        await _publish(
            EventType.TASK_STATUS_CHANGED, task, member.user_id, previous_status=before["status"]
        )
    return task


async def create_task(session: AsyncSession, member: Member, data: TaskCreate) -> Task:
    await _check_assignee(session, member, data.assignee_id)
    task = Task(
        family_id=member.family_id,
        title=data.title,
        description=data.description,
        status=TaskStatus.TODO,
        priority=data.priority,
        due_at=data.due_at,
        assignee_id=data.assignee_id,
        visibility=data.visibility,
        created_by=member.user_id,
        labels=await _family_labels(session, member, data.label_ids),
    )
    session.add(task)
    await session.commit()
    await _publish(EventType.TASK_CREATED, task, member.user_id)
    return task


async def update_task(
    session: AsyncSession, member: Member, task_id: uuid.UUID, data: TaskUpdate
) -> Task:
    task = await _task_to_change(session, member, task_id)
    if data.version != task.version:
        raise ConflictError("The task was changed by someone else")
    before = _state(task)
    fields = data.model_fields_set
    for name in ("title", "description", "priority", "due_at", "visibility"):
        if name in fields:
            setattr(task, name, getattr(data, name))
    if data.status is not None:
        _set_status(task, data.status)
    if data.label_ids is not None:
        task.labels = await _family_labels(session, member, data.label_ids)
    return await _save(session, member, task, before)


async def change_status(
    session: AsyncSession, member: Member, task_id: uuid.UUID, status: TaskStatus
) -> Task:
    task = await _task_to_change(session, member, task_id)
    before = _state(task)
    _set_status(task, status)
    return await _save(session, member, task, before)


async def assign_task(
    session: AsyncSession, member: Member, task_id: uuid.UUID, assignee_id: uuid.UUID | None
) -> Task:
    task = await _task_to_change(session, member, task_id)
    await _check_assignee(session, member, assignee_id)
    before = _state(task)
    task.assignee_id = assignee_id
    return await _save(session, member, task, before)


async def delete_task(session: AsyncSession, member: Member, task_id: uuid.UUID) -> None:
    task = await get_task(session, member, task_id)
    if not (member.is_admin or member.user_id == task.created_by):
        raise ForbiddenError("Only an admin or the creator can delete this task")
    await session.delete(task)
    await session.commit()
    await _publish(EventType.TASK_DELETED, task, member.user_id)


async def unassign_member(session: AsyncSession, family_id: uuid.UUID, user_id: uuid.UUID) -> None:
    # A user who left the family: their tasks stay, without an assignee. actor_id is null,
    # task-service makes this change itself.
    tasks = list(
        await session.scalars(
            select(Task).where(Task.family_id == family_id, Task.assignee_id == user_id)
        )
    )
    for task in tasks:
        task.assignee_id = None
    # A concurrent edit ends in StaleDataError: the consumer retries the whole event.
    await session.commit()
    for task in tasks:
        await _publish(EventType.TASK_UPDATED, task, None, changes=["assignee_id"])
