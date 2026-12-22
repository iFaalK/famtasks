import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Activity
from app.services import sync
from tests.conftest import auth

ACTIVITY = "/api/collab/activity"
FAMILY = uuid.uuid4()
ALICE_ID, BOB_ID = uuid.uuid4(), uuid.uuid4()
ALICE = auth(ALICE_ID, FAMILY)
BOB = auth(BOB_ID, FAMILY)
START = datetime(2026, 12, 22, 10, tzinfo=UTC)


async def add(
    sessions: async_sessionmaker[AsyncSession],
    minute: int,
    action: str,
    private_to: list[uuid.UUID] | None = None,
    family_id: uuid.UUID = FAMILY,
) -> None:
    async with sessions() as session:
        session.add(
            Activity(
                event_id=uuid.uuid4(),
                family_id=family_id,
                actor_id=ALICE_ID,
                actor_name="Alice",
                action=action,
                details={"event": "task.created"},
                private_to=private_to,
                occurred_at=START + timedelta(minutes=minute),
            )
        )
        await session.commit()


async def actions(api: httpx.AsyncClient, headers: dict[str, str], **params: object) -> list:
    response = await api.get(ACTIVITY, params=params, headers=headers)
    assert response.status_code == 200, response.text
    return [item["action"] for item in response.json()["items"]]


async def test_newest_first_and_paginated(
    api: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    for minute in range(5):
        await add(sessions, minute, f"a{minute}")
    await add(sessions, 9, "other family", family_id=uuid.uuid4())

    body = (await api.get(ACTIVITY, params={"page": 2, "limit": 2}, headers=ALICE)).json()
    assert [item["action"] for item in body["items"]] == ["a2", "a1"]
    assert (body["total"], body["page"], body["limit"], body["totalPages"]) == (5, 2, 2, 3)
    item = body["items"][0]
    assert (item["actorName"], item["details"], item["taskId"]) == (
        "Alice",
        {"event": "task.created"},
        None,
    )
    assert item["occurredAt"].startswith("2026-12-22T10:02:00")


async def test_private_entries(
    api: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await add(sessions, 0, "public")
    await add(sessions, 1, "alice only", private_to=[ALICE_ID])

    assert await actions(api, ALICE) == ["alice only", "public"]
    assert await actions(api, BOB) == ["public"]


async def test_comment_appears_in_the_feed(
    api: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    async with sessions() as session:
        await sync.save_user(session, BOB_ID, "Bob")
        payload = {
            "task_id": str(uuid.uuid4()),
            "title": "Buy milk",
            "visibility": "private",
            "created_by": str(ALICE_ID),
            "assignee_id": str(BOB_ID),
            "version": 1,
        }
        await sync.save_task(session, FAMILY, payload)
        await session.commit()
    body = {"taskId": payload["task_id"], "body": "Bought"}
    await api.post("/api/collab/comments", json=body, headers=BOB)

    [item] = (await api.get(ACTIVITY, headers=ALICE)).json()["items"]
    assert (item["actorName"], item["action"], item["taskTitle"]) == (
        "Bob",
        "прокоментував(-ла) завдання",
        "Buy milk",
    )
    assert await actions(api, auth(uuid.uuid4(), FAMILY)) == []  # private task
