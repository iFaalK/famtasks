import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Activity, User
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


def private_to(task: dict[str, Any]) -> list[uuid.UUID] | None:
    if task["visibility"] != "private":
        return None
    return [uuid.UUID(user_id) for user_id in (task["created_by"], task["assignee_id"]) if user_id]


async def record(
    session: AsyncSession,
    event: EventEnvelope,
    *,
    actor_id: uuid.UUID,
    action: str,
    task: dict[str, Any] | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    actor_name = await session.scalar(select(User.display_name).where(User.id == actor_id))
    statement = insert(Activity).values(
        event_id=event.event_id,
        family_id=event.family_id,
        actor_id=actor_id,
        actor_name=actor_name,
        action=action,
        task_id=uuid.UUID(task["task_id"]) if task else None,
        task_title=task["title"] if task else None,
        details={"event": event.type, **(details or {})},
        private_to=private_to(task) if task else None,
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
