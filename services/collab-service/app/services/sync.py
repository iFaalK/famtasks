import uuid
from typing import Any

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Task, User


async def save_user(session: AsyncSession, user_id: uuid.UUID, display_name: str) -> None:
    statement = insert(User).values(id=user_id, display_name=display_name)
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[User.id], set_={"display_name": statement.excluded.display_name}
        )
    )


async def save_task(session: AsyncSession, family_id: uuid.UUID, payload: dict[str, Any]) -> None:
    values = {
        "id": uuid.UUID(payload["task_id"]),
        "family_id": family_id,
        "title": payload["title"],
        "visibility": payload["visibility"],
        "created_by": uuid.UUID(payload["created_by"]),
        "assignee_id": uuid.UUID(payload["assignee_id"]) if payload["assignee_id"] else None,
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
    await session.execute(delete(Task).where(Task.id == task_id))  # comments go by cascade
