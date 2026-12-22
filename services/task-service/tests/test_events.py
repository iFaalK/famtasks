import uuid

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from famtasks_common.events import EventEnvelope
from tests.conftest import auth, join

TASKS = "/api/tasks"
FAMILY = uuid.uuid4()
ALICE_ID, BOB_ID = uuid.uuid4(), uuid.uuid4()
ALICE = auth(ALICE_ID, FAMILY)


@pytest.fixture(autouse=True)
async def members(sessions: async_sessionmaker[AsyncSession]) -> None:
    await join(sessions, FAMILY, ALICE_ID, BOB_ID)


def payloads(events: list[EventEnvelope]) -> list[tuple[str, dict]]:
    return [(e.type, e.model_dump(mode="json")["payload"]) for e in events]


async def create(api: httpx.AsyncClient) -> dict:
    response = await api.post(TASKS, json={"title": "Buy milk"}, headers=ALICE)
    assert response.status_code == 201
    return response.json()


async def test_created(api: httpx.AsyncClient, events: list[EventEnvelope]) -> None:
    task = await create(api)
    [event] = events
    assert (event.type, event.producer, event.family_id) == (
        "task.created",
        "task-service",
        FAMILY,
    )
    assert event.model_dump(mode="json")["payload"] == {
        "task_id": task["id"],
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
    }


async def test_update_publishes_changed_fields(
    api: httpx.AsyncClient, events: list[EventEnvelope]
) -> None:
    task = await create(api)
    events.clear()
    body = {"title": "Buy oat milk", "priority": "medium", "status": "in_progress", "version": 1}
    await api.patch(f"{TASKS}/{task['id']}", json=body, headers=ALICE)

    [(updated, payload), (status_changed, status_payload)] = payloads(events)
    assert updated == "task.updated"
    assert payload["changes"] == ["title"]  # priority was sent but did not change
    assert payload["title"] == "Buy oat milk" and payload["version"] == 2
    assert status_changed == "task.status_changed"
    assert status_payload["previous_status"] == "todo"
    assert status_payload["status"] == "in_progress"


async def test_status_assign_and_delete(
    api: httpx.AsyncClient, events: list[EventEnvelope]
) -> None:
    task = await create(api)
    url = f"{TASKS}/{task['id']}"
    events.clear()

    await api.post(f"{url}/complete", headers=ALICE)
    await api.post(f"{url}/assign", json={"assigneeId": str(BOB_ID)}, headers=ALICE)
    await api.delete(url, headers=ALICE)

    [(complete, done), (assign, assigned), (delete, deleted)] = payloads(events)
    assert (complete, done["status"], done["previous_status"]) == (
        "task.status_changed",
        "done",
        "todo",
    )
    assert done["completed_at"] is not None
    assert (assign, assigned["changes"], assigned["assignee_id"]) == (
        "task.updated",
        ["assignee_id"],
        str(BOB_ID),
    )
    assert (delete, deleted["task_id"]) == ("task.deleted", task["id"])


async def test_no_event_without_a_change(
    api: httpx.AsyncClient, events: list[EventEnvelope]
) -> None:
    task = await create(api)
    url = f"{TASKS}/{task['id']}"
    events.clear()

    await api.patch(url, json={"title": "Buy milk", "version": 1}, headers=ALICE)  # same value
    await api.patch(url, json={"title": "x", "version": 1}, headers=ALICE)  # stale: 409
    await api.delete(url, headers=auth(BOB_ID, FAMILY))  # not allowed: 403
    assert events == []
