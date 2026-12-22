import uuid

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.events import consumer
from famtasks_common.events import EventEnvelope, EventType
from tests.conftest import auth

TASKS = "/api/tasks"
FAMILY, OTHER_FAMILY = uuid.uuid4(), uuid.uuid4()
ALICE_ID, BOB_ID = uuid.uuid4(), uuid.uuid4()
ALICE = auth(ALICE_ID, FAMILY)


@pytest.fixture(autouse=True)
def db_for_consumer(
    sessions: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(consumer, "SessionLocal", sessions)


async def deliver(event_type: EventType, family_id: uuid.UUID, user_id: uuid.UUID) -> None:
    event = EventEnvelope(
        type=event_type,
        producer="user-service",
        family_id=family_id,
        payload={"user_id": str(user_id)},
    )
    handler = (
        consumer.member_joined
        if event_type == EventType.FAMILY_MEMBER_JOINED
        else consumer.member_removed
    )
    await handler(event)


async def create(api: httpx.AsyncClient, **body: object) -> httpx.Response:
    return await api.post(TASKS, json={"title": "Buy milk", **body}, headers=ALICE)


async def test_assignee_must_be_a_family_member(api: httpx.AsyncClient) -> None:
    response = await create(api, assigneeId=str(BOB_ID))
    assert response.status_code == 422
    assert response.json()["error"]["message"] == "Assignee is not a family member"

    await deliver(EventType.FAMILY_MEMBER_JOINED, FAMILY, BOB_ID)
    task = (await create(api, assigneeId=str(BOB_ID))).json()
    assert task["assigneeId"] == str(BOB_ID)

    stranger = {"assigneeId": str(uuid.uuid4())}
    response = await api.post(f"{TASKS}/{task['id']}/assign", json=stranger, headers=ALICE)
    assert response.status_code == 422


async def test_removed_member_is_unassigned(
    api: httpx.AsyncClient, events: list[EventEnvelope]
) -> None:
    await deliver(EventType.FAMILY_MEMBER_JOINED, FAMILY, BOB_ID)
    bobs = (await create(api, assigneeId=str(BOB_ID))).json()
    unassigned = (await create(api)).json()
    events.clear()

    await deliver(EventType.FAMILY_MEMBER_REMOVED, FAMILY, BOB_ID)

    task = (await api.get(f"{TASKS}/{bobs['id']}", headers=ALICE)).json()
    assert (task["assigneeId"], task["version"]) == (None, 2)
    untouched = (await api.get(f"{TASKS}/{unassigned['id']}", headers=ALICE)).json()
    assert untouched["version"] == 1

    [event] = events
    payload = event.model_dump(mode="json")["payload"]
    assert event.type == "task.updated"
    assert (payload["task_id"], payload["changes"], payload["actor_id"]) == (
        bobs["id"],
        ["assignee_id"],
        None,
    )

    assert (await create(api, assigneeId=str(BOB_ID))).status_code == 422
    await deliver(EventType.FAMILY_MEMBER_REMOVED, FAMILY, BOB_ID)  # redelivery: nothing to do
    assert len(events) == 1


async def test_late_removal_keeps_the_new_family(api: httpx.AsyncClient) -> None:
    await deliver(EventType.FAMILY_MEMBER_JOINED, OTHER_FAMILY, BOB_ID)
    await deliver(EventType.FAMILY_MEMBER_JOINED, FAMILY, BOB_ID)  # moved to Alice's family
    await deliver(EventType.FAMILY_MEMBER_REMOVED, OTHER_FAMILY, BOB_ID)

    assert (await create(api, assigneeId=str(BOB_ID))).status_code == 201
