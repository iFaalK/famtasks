import uuid
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.events import consumer
from app.models import Activity, Comment, Task, User
from famtasks_common.events import EventEnvelope, EventType

FAMILY = uuid.uuid4()
ALICE_ID, BOB_ID = uuid.uuid4(), uuid.uuid4()
TASK_ID = uuid.uuid4()


@pytest.fixture(autouse=True)
def db_for_consumer(
    sessions: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(consumer, "SessionLocal", sessions)


def event(event_type: EventType, payload: dict[str, Any], **envelope: Any) -> EventEnvelope:
    producer = "task-service" if event_type.startswith("task.") else "user-service"
    return EventEnvelope(
        type=event_type, producer=producer, family_id=FAMILY, payload=payload, **envelope
    )


def task(**overrides: Any) -> dict[str, Any]:
    return {
        "task_id": str(TASK_ID),
        "title": "Buy milk",
        "status": "todo",
        "priority": "medium",
        "assignee_id": None,
        "due_at": None,
        "visibility": "family",
        "created_by": str(ALICE_ID),
        "completed_at": None,
        "version": 1,
        "actor_id": str(ALICE_ID),
        **overrides,
    }


async def joined(user_id: uuid.UUID, name: str) -> None:
    payload = {"user_id": str(user_id), "display_name": name, "role": "member"}
    await consumer.member_joined(event(EventType.FAMILY_MEMBER_JOINED, payload))


async def feed(sessions: async_sessionmaker[AsyncSession]) -> list[Activity]:
    async with sessions() as session:
        return list(await session.scalars(select(Activity).order_by(Activity.occurred_at)))


async def test_member_joined(sessions: async_sessionmaker[AsyncSession]) -> None:
    payload = {"user_id": str(ALICE_ID), "display_name": "Alice", "role": "admin"}
    first = event(EventType.FAMILY_MEMBER_JOINED, payload)
    await consumer.member_joined(first)
    await consumer.member_joined(first)  # redelivery

    [entry] = await feed(sessions)
    assert (entry.actor_id, entry.actor_name, entry.action) == (
        ALICE_ID,
        "Alice",
        "приєднався(-лася) до сім'ї",
    )
    assert entry.family_id == FAMILY and entry.task_id is None
    async with sessions() as session:
        assert (await session.get(User, ALICE_ID)).display_name == "Alice"


async def test_task_events_build_the_snapshot_and_the_feed(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await joined(ALICE_ID, "Alice")
    await consumer.task_event(event(EventType.TASK_CREATED, task()))
    updated = task(title="Buy oat milk", version=2, changes=["title"])
    await consumer.task_event(event(EventType.TASK_UPDATED, updated))
    done = task(title="Buy oat milk", status="done", version=3, previous_status="todo")
    await consumer.task_event(event(EventType.TASK_STATUS_CHANGED, done))

    async with sessions() as session:
        snapshot = await session.get(Task, TASK_ID)
    assert (snapshot.title, snapshot.version, snapshot.family_id) == ("Buy oat milk", 3, FAMILY)

    _, created, renamed, completed = await feed(sessions)
    assert (created.action, created.task_title, created.actor_name) == (
        "створив(-ла) завдання",
        "Buy milk",
        "Alice",
    )
    assert renamed.details == {"event": "task.updated", "changes": ["title"]}
    assert completed.action == "виконав(-ла) завдання"
    assert completed.details == {"event": "task.status_changed", "from": "todo", "to": "done"}
    assert created.private_to is None


async def test_older_version_does_not_roll_back(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await consumer.task_event(
        event(EventType.TASK_UPDATED, task(title="new", version=3, changes=[]))
    )
    await consumer.task_event(
        event(EventType.TASK_UPDATED, task(title="old", version=2, changes=[]))
    )

    async with sessions() as session:
        assert (await session.get(Task, TASK_ID)).title == "new"


async def test_private_task_entry_is_limited(sessions: async_sessionmaker[AsyncSession]) -> None:
    private = task(visibility="private", assignee_id=str(BOB_ID))
    await consumer.task_event(event(EventType.TASK_CREATED, private))

    [entry] = await feed(sessions)
    assert entry.private_to == [ALICE_ID, BOB_ID]


async def test_change_by_task_service_is_not_in_the_feed(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await consumer.task_event(event(EventType.TASK_CREATED, task(assignee_id=str(BOB_ID))))
    unassigned = task(version=2, actor_id=None, changes=["assignee_id"])
    await consumer.task_event(event(EventType.TASK_UPDATED, unassigned))

    assert len(await feed(sessions)) == 1
    async with sessions() as session:
        assert (await session.get(Task, TASK_ID)).assignee_id is None


async def test_deleted_task_takes_its_comments(sessions: async_sessionmaker[AsyncSession]) -> None:
    await consumer.task_event(event(EventType.TASK_CREATED, task()))
    async with sessions() as session:
        session.add(Comment(task_id=TASK_ID, family_id=FAMILY, author_id=BOB_ID, body="ok"))
        await session.commit()

    await consumer.task_event(event(EventType.TASK_DELETED, task(version=2)))

    async with sessions() as session:
        assert await session.get(Task, TASK_ID) is None
        assert list(await session.scalars(select(Comment))) == []
    assert (await feed(sessions))[-1].task_title == "Buy milk"  # the entry keeps the title


async def test_role_change_and_removal(sessions: async_sessionmaker[AsyncSession]) -> None:
    await joined(BOB_ID, "Bob")
    role = {"user_id": str(BOB_ID), "role": "admin"}
    await consumer.member_role_changed(event(EventType.FAMILY_MEMBER_ROLE_CHANGED, role))
    await consumer.member_removed(event(EventType.FAMILY_MEMBER_REMOVED, {"user_id": str(BOB_ID)}))

    actions = [(entry.actor_name, entry.action) for entry in await feed(sessions)]
    assert actions[1:] == [("Bob", "тепер адміністратор"), ("Bob", "більше не в сім'ї")]


async def test_events_are_sent_to_the_family(sent: list[tuple[str, dict, set | None]]) -> None:
    await joined(BOB_ID, "Bob")
    await consumer.task_event(event(EventType.TASK_CREATED, task()))
    private = task(visibility="private", assignee_id=str(BOB_ID), version=2, changes=["visibility"])
    await consumer.task_event(event(EventType.TASK_UPDATED, private))

    [(joined_type, member, _), (created, data, everyone), (updated, _, only)] = sent
    assert (joined_type, member["userId"], member["displayName"]) == (
        "family.member_joined",
        str(BOB_ID),
        "Bob",
    )
    assert (created, data["taskId"], data["actorId"], everyone) == (
        "task.created",
        str(TASK_ID),
        str(ALICE_ID),
        None,
    )
    assert (updated, only) == ("task.updated", {ALICE_ID, BOB_ID})


async def test_calendar_events_are_relayed(sent: list[tuple[str, dict, set | None]]) -> None:
    payload = {"event_id": str(uuid.uuid4()), "title": "Dinner", "actor_id": str(ALICE_ID)}
    types = ["calendar.event_created", "calendar.event_updated", "calendar.event_deleted"]
    for event_type in types:
        await consumer.consumer._handlers[event_type](event(event_type, payload))

    data = {"eventId": payload["event_id"], "title": "Dinner", "actorId": str(ALICE_ID)}
    assert sent == [(event_type, data, None) for event_type in types]
