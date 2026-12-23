import uuid

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.services import sync
from famtasks_common.events import EventEnvelope
from tests.conftest import auth

CALENDAR = "/api/calendar"
EVENTS = "/api/calendar/events"
FAMILY = uuid.uuid4()
ADMIN_ID, ALICE_ID, BOB_ID = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
ADMIN = auth(ADMIN_ID, FAMILY, "admin")
ALICE = auth(ALICE_ID, FAMILY)
BOB = auth(BOB_ID, FAMILY)
TASK_ID, PRIVATE_ID, UNDATED_ID = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
DECEMBER = {"from": "2026-12-01T00:00:00Z", "to": "2027-01-01T00:00:00Z"}


@pytest.fixture(autouse=True)
async def family(sessions: async_sessionmaker[AsyncSession]) -> None:
    async with sessions() as session:
        for user_id in (ADMIN_ID, ALICE_ID, BOB_ID):
            await sync.add_member(session, FAMILY, user_id)
        for task_id, due_at, visibility in [
            (TASK_ID, "2026-12-24T18:00:00+00:00", "family"),
            (PRIVATE_ID, "2026-12-20T09:00:00+00:00", "private"),
            (UNDATED_ID, None, "family"),
        ]:
            payload = {
                "task_id": str(task_id),
                "title": f"task {task_id}",
                "status": "todo",
                "due_at": due_at,
                "assignee_id": None,
                "visibility": visibility,
                "created_by": str(ALICE_ID),
                "version": 1,
            }
            await sync.save_task(session, FAMILY, payload)
        await session.commit()


async def create(api: httpx.AsyncClient, headers: dict[str, str] = ALICE, **body: object) -> dict:
    data = {
        "title": "Dinner",
        "startsAt": "2026-12-24T17:00:00Z",
        "endsAt": "2026-12-24T19:00:00Z",
        **body,
    }
    response = await api.post(EVENTS, json=data, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def test_create_and_read_the_month(
    api: httpx.AsyncClient, events: list[EventEnvelope]
) -> None:
    dinner = await create(
        api,
        description="  ",
        taskId=str(TASK_ID),
        participantIds=[str(BOB_ID), str(BOB_ID)],
    )
    assert (dinner["description"], dinner["allDay"], dinner["participantIds"]) == (
        None,
        False,
        [str(BOB_ID)],
    )
    assert dinner["createdBy"] == str(ALICE_ID) and dinner["familyId"] == str(FAMILY)
    await create(
        api, title="January", startsAt="2027-01-05T10:00:00Z", endsAt="2027-01-05T11:00:00Z"
    )

    body = (await api.get(CALENDAR, params=DECEMBER, headers=BOB)).json()
    assert [event["title"] for event in body["events"]] == ["Dinner"]
    assert body["deadlines"] == [
        {
            "taskId": str(TASK_ID),
            "title": f"task {TASK_ID}",
            "dueAt": "2026-12-24T18:00:00Z",
            "assigneeId": None,
            "status": "todo",
        }
    ]
    alice = (await api.get(CALENDAR, params=DECEMBER, headers=ALICE)).json()
    assert len(alice["deadlines"]) == 2  # her private task too

    [published, _] = events
    payload = published.model_dump(mode="json")["payload"]
    assert (published.type, payload["event_id"], payload["actor_id"]) == (
        "calendar.event_created",
        dinner["id"],
        str(ALICE_ID),
    )


async def test_event_overlapping_the_range_is_included(api: httpx.AsyncClient) -> None:
    await create(
        api, title="New Year", startsAt="2026-12-31T22:00:00Z", endsAt="2027-01-01T02:00:00Z"
    )
    january = {"from": "2027-01-01T00:00:00Z", "to": "2027-02-01T00:00:00Z"}
    body = (await api.get(CALENDAR, params=january, headers=ALICE)).json()
    assert [event["title"] for event in body["events"]] == ["New Year"]


@pytest.mark.parametrize(
    "body",
    [
        {"title": " "},
        {"endsAt": "2026-12-24T16:00:00Z"},
        {"taskId": str(uuid.uuid4())},
        {"taskId": str(PRIVATE_ID)},  # Bob does not see it
        {"participantIds": [str(uuid.uuid4())]},
    ],
)
async def test_invalid_event_is_422(api: httpx.AsyncClient, body: dict) -> None:
    data = {
        "title": "Dinner",
        "startsAt": "2026-12-24T17:00:00Z",
        "endsAt": "2026-12-24T19:00:00Z",
        **body,
    }
    response = await api.post(EVENTS, json=data, headers=BOB)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


async def test_trailing_slash_is_answered_not_redirected(api: httpx.AsyncClient) -> None:
    response = await api.get(f"{CALENDAR}/", params=DECEMBER, headers=ALICE)
    assert response.status_code == 200
    assert response.json() == (await api.get(CALENDAR, params=DECEMBER, headers=ALICE)).json()


async def test_bad_range_is_422(api: httpx.AsyncClient) -> None:
    backwards = {"from": DECEMBER["to"], "to": DECEMBER["from"]}
    assert (await api.get(CALENDAR, params=backwards, headers=ALICE)).status_code == 422
    assert (await api.get(CALENDAR, headers=ALICE)).status_code == 422


async def test_partial_update(api: httpx.AsyncClient, events: list[EventEnvelope]) -> None:
    dinner = await create(api, description="at home", participantIds=[str(BOB_ID)])
    url = f"{EVENTS}/{dinner['id']}"
    events.clear()

    response = await api.patch(url, json={"title": "Late dinner"}, headers=ALICE)
    assert response.json()["title"] == "Late dinner"
    assert response.json()["description"] == "at home"  # absent from the body: unchanged
    assert response.json()["participantIds"] == [str(BOB_ID)]
    assert [e.type for e in events] == ["calendar.event_updated"]

    cleared = await api.patch(url, json={"description": None, "allDay": True}, headers=ALICE)
    assert (cleared.json()["description"], cleared.json()["allDay"]) == (None, True)
    backwards = {"endsAt": "2026-12-24T16:00:00Z"}
    assert (await api.patch(url, json=backwards, headers=ALICE)).status_code == 422
    assert (await api.patch(url, json={"title": None}, headers=ALICE)).status_code == 422


async def test_creator_or_admin_changes(api: httpx.AsyncClient) -> None:
    url = f"{EVENTS}/{(await create(api))['id']}"
    assert (await api.patch(url, json={"title": "x"}, headers=BOB)).status_code == 403
    assert (await api.delete(url, headers=BOB)).status_code == 403
    assert (await api.patch(url, json={"title": "x"}, headers=ADMIN)).status_code == 200
    other_family = auth(uuid.uuid4(), uuid.uuid4(), "admin")
    assert (await api.delete(url, headers=other_family)).status_code == 404


async def test_delete(api: httpx.AsyncClient, events: list[EventEnvelope]) -> None:
    url = f"{EVENTS}/{(await create(api))['id']}"
    assert (await api.delete(url, headers=ALICE)).status_code == 204
    assert (await api.get(CALENDAR, params=DECEMBER, headers=ALICE)).json()["events"] == []
    assert events[-1].type == "calendar.event_deleted"
