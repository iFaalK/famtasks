import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.events import consumer
from app.models import Event, FamilyMember, IcalToken, Task
from famtasks_common.events import EventEnvelope, EventType

FAMILY, OTHER_FAMILY = uuid.uuid4(), uuid.uuid4()
ALICE_ID, BOB_ID = uuid.uuid4(), uuid.uuid4()
TASK_ID = uuid.uuid4()
NOON = datetime(2026, 12, 24, 12, tzinfo=UTC)


@pytest.fixture(autouse=True)
def db_for_consumer(
    sessions: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(consumer, "SessionLocal", sessions)


def event(
    event_type: EventType, payload: dict[str, Any], family_id: uuid.UUID = FAMILY
) -> EventEnvelope:
    return EventEnvelope(type=event_type, producer="test", family_id=family_id, payload=payload)


def task(**overrides: Any) -> dict[str, Any]:
    return {
        "task_id": str(TASK_ID),
        "title": "Pay rent",
        "status": "todo",
        "priority": "medium",
        "assignee_id": None,
        "due_at": NOON.isoformat(),
        "visibility": "family",
        "created_by": str(ALICE_ID),
        "completed_at": None,
        "version": 1,
        "actor_id": str(ALICE_ID),
        **overrides,
    }


async def member(user_id: uuid.UUID, family_id: uuid.UUID, joined: bool = True) -> None:
    event_type = EventType.FAMILY_MEMBER_JOINED if joined else EventType.FAMILY_MEMBER_REMOVED
    handler = consumer.member_joined if joined else consumer.member_removed
    await handler(event(event_type, {"user_id": str(user_id)}, family_id))


async def test_tasks_are_copied(sessions: async_sessionmaker[AsyncSession]) -> None:
    await consumer.task_event(event(EventType.TASK_CREATED, task()))
    done = task(status="done", due_at=None, assignee_id=str(BOB_ID), version=3)
    await consumer.task_event(event(EventType.TASK_STATUS_CHANGED, done))
    await consumer.task_event(event(EventType.TASK_UPDATED, task(title="late", version=2)))

    async with sessions() as session:
        copy = await session.get(Task, TASK_ID)
    assert (copy.title, copy.status, copy.due_at, copy.assignee_id, copy.version) == (
        "Pay rent",
        "done",
        None,
        BOB_ID,
        3,
    )

    await consumer.task_event(event(EventType.TASK_DELETED, task(version=4)))
    async with sessions() as session:
        assert await session.get(Task, TASK_ID) is None


async def test_due_date_keeps_its_moment(sessions: async_sessionmaker[AsyncSession]) -> None:
    kyiv_evening = "2026-12-24T21:30:00+02:00"
    await consumer.task_event(event(EventType.TASK_CREATED, task(due_at=kyiv_evening)))
    async with sessions() as session:
        due_at = (await session.get(Task, TASK_ID)).due_at
    assert due_at == datetime(2026, 12, 24, 19, 30, tzinfo=UTC)


async def test_removed_member_loses_feed_and_participation(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await member(ALICE_ID, FAMILY)
    await member(BOB_ID, FAMILY)
    async with sessions() as session:
        session.add(IcalToken(user_id=BOB_ID, family_id=FAMILY, token_hash="h" * 64))
        session.add(
            Event(
                family_id=FAMILY,
                title="Dinner",
                starts_at=NOON,
                ends_at=NOON,
                all_day=False,
                created_by=ALICE_ID,
                participant_ids=[ALICE_ID, BOB_ID],
            )
        )
        await session.commit()

    await member(BOB_ID, FAMILY, joined=False)
    await member(BOB_ID, FAMILY, joined=False)  # redelivery

    async with sessions() as session:
        assert [m.user_id for m in await session.scalars(select(FamilyMember))] == [ALICE_ID]
        assert await session.get(IcalToken, BOB_ID) is None
        dinner = await session.scalar(select(Event))
    assert dinner.participant_ids == [ALICE_ID]


async def test_late_removal_keeps_the_new_family(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await member(BOB_ID, OTHER_FAMILY)
    await member(BOB_ID, FAMILY)
    async with sessions() as session:
        session.add(IcalToken(user_id=BOB_ID, family_id=FAMILY, token_hash="h" * 64))
        await session.commit()

    await member(BOB_ID, OTHER_FAMILY, joined=False)

    async with sessions() as session:
        assert (await session.get(FamilyMember, BOB_ID)).family_id == FAMILY
        assert await session.get(IcalToken, BOB_ID) is not None
