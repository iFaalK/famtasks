import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Event, Task
from app.services import ical, sync
from tests.conftest import auth

KYIV = ZoneInfo("Europe/Kyiv")
NOW = datetime(2026, 12, 22, 12, tzinfo=UTC)
FAMILY = uuid.uuid4()
ALICE_ID, BOB_ID = uuid.uuid4(), uuid.uuid4()
ALICE, BOB = auth(ALICE_ID, FAMILY), auth(BOB_ID, FAMILY)


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def event(**fields: object) -> Event:
    values: dict = {
        "id": uuid.uuid4(),
        "title": "Dinner",
        "description": None,
        "starts_at": utc("2026-12-24T17:00"),
        "ends_at": utc("2026-12-24T19:00"),
        "all_day": False,
        "updated_at": NOW,
        **fields,
    }
    return Event(**values)


def vevents(body: str) -> list[list[str]]:
    unfolded = body.replace("\r\n ", "").split("\r\n")
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in unfolded:
        if line == "BEGIN:VEVENT":
            current = []
        elif line == "END:VEVENT":
            blocks.append(current)
            current = []
        else:
            current.append(line)
    return blocks


def test_timed_event_and_deadline() -> None:
    dinner = event()
    task = Task(id=uuid.uuid4(), title="Buy gifts", due_at=utc("2026-12-23T16:00"))
    body = ical.render([dinner], [task], KYIV, NOW)

    assert body.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n")
    assert body.endswith("END:VCALENDAR\r\n")
    [first, second] = vevents(body)
    assert first == [
        f"UID:event-{dinner.id}@famtasks.app",
        "DTSTAMP:20261222T120000Z",
        "DTSTART:20261224T170000Z",
        "DTEND:20261224T190000Z",
        "SUMMARY:Dinner",
        "LAST-MODIFIED:20261222T120000Z",
    ]
    assert second == [
        f"UID:task-{task.id}@famtasks.app",
        "DTSTAMP:20261222T120000Z",
        "DTSTART:20261223T160000Z",
        "SUMMARY:Дедлайн: Buy gifts",
    ]


@pytest.mark.parametrize(
    ("starts_at", "ends_at", "dates"),
    [
        # Local midnight is 22:00 UTC the day before in winter.
        ("2026-12-23T22:00", "2026-12-24T22:00", ("20261224", "20261225")),
        ("2026-12-23T22:00", "2026-12-26T22:00", ("20261224", "20261227")),
        ("2026-12-23T22:00", "2026-12-24T16:00", ("20261224", "20261225")),
        ("2026-12-23T22:00", "2026-12-23T22:00", ("20261224", "20261225")),
    ],
)
def test_all_day_event_is_local_dates(starts_at: str, ends_at: str, dates: tuple) -> None:
    holiday = event(all_day=True, starts_at=utc(starts_at), ends_at=utc(ends_at))
    [lines] = vevents(ical.render([holiday], [], KYIV, NOW))
    assert lines[2:4] == [f"DTSTART;VALUE=DATE:{dates[0]}", f"DTEND;VALUE=DATE:{dates[1]}"]


def test_text_is_escaped_and_folded() -> None:
    description = "Візьми: хліб, сир; вино\\сік\n торт " + "дуже " * 20
    body = ical.render([event(description=description)], [], KYIV, NOW)

    raw = body.split("\r\n")
    assert all(len(line.encode()) <= 75 for line in raw)
    assert any(line.startswith(" ") for line in raw)
    [lines] = vevents(body)
    assert "DESCRIPTION:Візьми: хліб\\, сир\\; вино\\\\сік\\n торт дуже " in lines[5]


@pytest.fixture(autouse=True)
async def family(sessions: async_sessionmaker[AsyncSession]) -> None:
    async with sessions() as session:
        for user_id in (ALICE_ID, BOB_ID):
            await sync.add_member(session, FAMILY, user_id)
        for title, status, visibility in [
            ("open", "todo", "family"),
            ("finished", "done", "family"),
            ("secret", "todo", "private"),
        ]:
            payload = {
                "task_id": str(uuid.uuid4()),
                "title": title,
                "status": status,
                "due_at": "2026-12-24T10:00:00+00:00",
                "assignee_id": None,
                "visibility": visibility,
                "created_by": str(ALICE_ID),
                "version": 1,
            }
            await sync.save_task(session, FAMILY, payload)
        await session.commit()


async def issue(api: httpx.AsyncClient, headers: dict[str, str]) -> str:
    response = await api.post("/api/calendar/ical-token", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["icalUrl"] == f"http://localhost/api/calendar/ical/{body['token']}.ics"
    return f"/api/calendar/ical/{body['token']}.ics"


async def test_feed_by_token(api: httpx.AsyncClient) -> None:
    data = {"title": "Dinner", "startsAt": "2026-12-24T17:00Z", "endsAt": "2026-12-24T19:00Z"}
    assert (await api.post("/api/calendar/events", json=data, headers=ALICE)).status_code == 201

    response = await api.get(await issue(api, BOB))
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/calendar; charset=utf-8"
    summaries = [line for line in response.text.split("\r\n") if line.startswith("SUMMARY:")]
    assert summaries == ["SUMMARY:Dinner", "SUMMARY:Дедлайн: open"]

    alice = (await api.get(await issue(api, ALICE))).text
    assert "SUMMARY:Дедлайн: secret" in alice


async def test_new_token_revokes_the_old(api: httpx.AsyncClient) -> None:
    old = await issue(api, BOB)
    new = await issue(api, BOB)
    assert (await api.get(old)).status_code == 404
    assert (await api.get(new)).status_code == 200
    assert (await api.get("/api/calendar/ical/unknown.ics")).status_code == 404


async def test_removed_member_loses_the_feed(
    api: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    url = await issue(api, BOB)
    async with sessions() as session:
        await sync.remove_member(session, FAMILY, BOB_ID)
        await session.commit()
    assert (await api.get(url)).status_code == 404
