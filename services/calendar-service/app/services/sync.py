import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, FamilyMember, IcalToken, Task


def _uuid(value: str | None) -> uuid.UUID | None:
    return uuid.UUID(value) if value else None


async def save_task(session: AsyncSession, family_id: uuid.UUID, payload: dict[str, Any]) -> None:
    values = {
        "id": uuid.UUID(payload["task_id"]),
        "family_id": family_id,
        "title": payload["title"],
        "status": payload["status"],
        "due_at": datetime.fromisoformat(payload["due_at"]) if payload["due_at"] else None,
        "assignee_id": _uuid(payload["assignee_id"]),
        "visibility": payload["visibility"],
        "created_by": uuid.UUID(payload["created_by"]),
        "version": payload["version"],
    }
    statement = insert(Task).values(**values)
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[Task.id],
            set_={name: statement.excluded[name] for name in values if name != "id"},
            # A late event with an older version must not roll the task back.
            where=Task.version < statement.excluded.version,
        )
    )


async def delete_task(session: AsyncSession, task_id: uuid.UUID) -> None:
    await session.execute(delete(Task).where(Task.id == task_id))


async def add_member(session: AsyncSession, family_id: uuid.UUID, user_id: uuid.UUID) -> None:
    # Upsert: the event can be redelivered, and a removed user can join another family.
    statement = insert(FamilyMember).values(user_id=user_id, family_id=family_id)
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[FamilyMember.user_id], set_={"family_id": family_id}
        )
    )


async def remove_member(session: AsyncSession, family_id: uuid.UUID, user_id: uuid.UUID) -> None:
    # By family too: a late event must not touch the family the user joined since.
    in_family = (FamilyMember.user_id == user_id) & (FamilyMember.family_id == family_id)
    await session.execute(delete(FamilyMember).where(in_family))
    # The feed URL would keep showing the family's calendar to someone who left it.
    await session.execute(
        delete(IcalToken).where(IcalToken.user_id == user_id, IcalToken.family_id == family_id)
    )
    await session.execute(
        update(Event)
        .where(Event.family_id == family_id, Event.participant_ids.contains([user_id]))
        .values(participant_ids=func.array_remove(Event.participant_ids, user_id))
    )
