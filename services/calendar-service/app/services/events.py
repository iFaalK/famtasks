"""The whole family sees family events; the creator or an admin changes and deletes them.
Deadlines are the family's tasks with a due date; a private one only for its creator and
assignee."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.events.publisher import publisher
from app.models import Event, FamilyMember, Task
from app.schemas.calendar import EventCreate, EventUpdate
from famtasks_common.auth import Member
from famtasks_common.errors import AppError, ForbiddenError, NotFoundError
from famtasks_common.events import EventType


class InvalidEventError(AppError):
    status_code, code, message = 422, "validation_error", "Invalid event"


def _task_visible_to(member: Member) -> ColumnElement[bool]:
    return (Task.family_id == member.family_id) & or_(
        Task.visibility == "family",
        Task.created_by == member.user_id,
        Task.assignee_id == member.user_id,
    )


async def get_range(
    session: AsyncSession, member: Member, start: datetime, end: datetime
) -> tuple[list[Event], list[Task]]:
    events = await session.scalars(
        select(Event)
        .where(Event.family_id == member.family_id, Event.starts_at < end, Event.ends_at >= start)
        .order_by(Event.starts_at, Event.id)
    )
    deadlines = await session.scalars(
        select(Task)
        .where(_task_visible_to(member), Task.due_at >= start, Task.due_at < end)
        .order_by(Task.due_at, Task.id)
    )
    return list(events), list(deadlines)


async def _check_links(
    session: AsyncSession,
    member: Member,
    task_id: uuid.UUID | None,
    participant_ids: list[uuid.UUID],
) -> None:
    if task_id is not None:
        task = await session.scalar(
            select(Task.id).where(Task.id == task_id, _task_visible_to(member))
        )
        if task is None:
            raise InvalidEventError("Unknown task")
    wanted = set(participant_ids)
    if wanted:
        found = await session.scalar(
            select(func.count())
            .select_from(FamilyMember)
            .where(FamilyMember.user_id.in_(wanted), FamilyMember.family_id == member.family_id)
        )
        if found != len(wanted):
            raise InvalidEventError("Participant is not a family member")


def _payload(event: Event, actor_id: uuid.UUID) -> dict[str, Any]:
    return {
        "event_id": event.id,
        "title": event.title,
        "starts_at": event.starts_at,
        "ends_at": event.ends_at,
        "all_day": event.all_day,
        "created_by": event.created_by,
        "task_id": event.task_id,
        "participant_ids": event.participant_ids,
        "actor_id": actor_id,
    }


async def _publish(event_type: EventType, event: Event, member: Member) -> None:
    await publisher.publish_event(event_type, event.family_id, _payload(event, member.user_id))


async def create_event(session: AsyncSession, member: Member, data: EventCreate) -> Event:
    participant_ids = list(dict.fromkeys(data.participant_ids))
    await _check_links(session, member, data.task_id, participant_ids)
    event = Event(
        family_id=member.family_id,
        title=data.title,
        description=data.description,
        starts_at=data.starts_at,
        ends_at=data.ends_at,
        all_day=data.all_day,
        created_by=member.user_id,
        task_id=data.task_id,
        participant_ids=participant_ids,
    )
    session.add(event)
    await session.commit()
    await _publish(EventType.CALENDAR_EVENT_CREATED, event, member)
    return event


async def _event_to_change(session: AsyncSession, member: Member, event_id: uuid.UUID) -> Event:
    event = await session.scalar(
        select(Event).where(Event.id == event_id, Event.family_id == member.family_id)
    )
    if event is None:
        raise NotFoundError("Event not found")
    if not (member.is_admin or event.created_by == member.user_id):
        raise ForbiddenError("Only the creator or an admin can change this event")
    return event


async def update_event(
    session: AsyncSession, member: Member, event_id: uuid.UUID, data: EventUpdate
) -> Event:
    event = await _event_to_change(session, member, event_id)
    fields = data.model_fields_set
    for name in ("title", "starts_at", "ends_at", "all_day", "participant_ids"):
        if name in fields and getattr(data, name) is None:
            raise InvalidEventError(f"{name} cannot be null")
    if data.participant_ids is not None:
        data.participant_ids = list(dict.fromkeys(data.participant_ids))
    await _check_links(
        session,
        member,
        data.task_id if "task_id" in fields else None,
        data.participant_ids or [],
    )
    for name in fields:
        setattr(event, name, getattr(data, name))
    if event.ends_at < event.starts_at:
        raise InvalidEventError("endsAt is before startsAt")
    await session.commit()
    await _publish(EventType.CALENDAR_EVENT_UPDATED, event, member)
    return event


async def delete_event(session: AsyncSession, member: Member, event_id: uuid.UUID) -> None:
    event = await _event_to_change(session, member, event_id)
    await session.delete(event)
    await session.commit()
    await _publish(EventType.CALENDAR_EVENT_DELETED, event, member)
