import uuid

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tests.conftest import auth, join

TASKS = "/api/tasks"
FAMILY = uuid.uuid4()
ALICE_ID, BOB_ID = uuid.uuid4(), uuid.uuid4()
ALICE = auth(ALICE_ID, FAMILY)
BOB = auth(BOB_ID, FAMILY)


@pytest.fixture(autouse=True)
async def members(sessions: async_sessionmaker[AsyncSession]) -> None:
    await join(sessions, FAMILY, ALICE_ID, BOB_ID)


async def create(api: httpx.AsyncClient, title: str, **body: object) -> str:
    response = await api.post(TASKS, json={"title": title, **body}, headers=ALICE)
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def titles(api: httpx.AsyncClient, headers: dict[str, str] = ALICE, **params: object) -> list:
    response = await api.get(TASKS, params=params, headers=headers)
    assert response.status_code == 200, response.text
    return [task["title"] for task in response.json()["items"]]


async def test_full_text_search(api: httpx.AsyncClient) -> None:
    await create(api, "Купити молоко", description="2 літри, вівсяне")
    await create(api, "Помити посуд")
    await create(api, "Buy milk", description="oat")

    assert await titles(api, q="молоко") == ["Купити молоко"]
    assert await titles(api, q="мол") == ["Купити молоко"]  # prefix, search as you type
    assert await titles(api, q="вівсяне") == ["Купити молоко"]  # description too
    assert await titles(api, q="BUY oat") == ["Buy milk"]  # every word, any case
    assert await titles(api, q="milk посуд") == []
    assert len(await titles(api, q="  !!! ")) == 3  # nothing searchable: no filter


async def test_search_matches_title_and_description(api: httpx.AsyncClient) -> None:
    # Sorting is by the requested field, not relevance: both matches are returned.
    await create(api, "Milk", dueAt="2026-12-21T10:00:00Z")
    await create(api, "Shop", description="milk", dueAt="2026-12-20T10:00:00Z")
    assert await titles(api, q="milk", sort="due_at:asc") == ["Shop", "Milk"]


async def test_filters(api: httpx.AsyncClient) -> None:
    label = (
        await api.post(
            "/api/tasks/labels", json={"name": "home", "color": "#000000"}, headers=ALICE
        )
    ).json()
    await create(api, "A", priority="high", assigneeId=str(BOB_ID), labelIds=[label["id"]])
    b = await create(api, "B", priority="low")
    await api.post(f"{TASKS}/{b}/complete", headers=ALICE)

    assert await titles(api, status="done") == ["B"]
    assert await titles(api, priority="high") == ["A"]
    assert await titles(api, assignee=str(BOB_ID)) == ["A"]
    assert await titles(api, label=label["id"]) == ["A"]
    assert await titles(api, priority="high", status="done") == []


async def test_due_date_range_includes_both_days(api: httpx.AsyncClient) -> None:
    await create(api, "19th", dueAt="2026-12-19T23:59:00Z")
    await create(api, "20th morning", dueAt="2026-12-20T00:00:00Z")
    await create(api, "21st evening", dueAt="2026-12-21T23:59:00Z")
    await create(api, "22nd", dueAt="2026-12-22T00:00:00Z")
    await create(api, "no due date")

    found = await titles(api, dueFrom="2026-12-20", dueTo="2026-12-21", sort="due_at:asc")
    assert found == ["20th morning", "21st evening"]
    assert await titles(api, dueFrom="2026-12-22") == ["22nd"]


async def test_sorting(api: httpx.AsyncClient) -> None:
    await create(api, "later", priority="low", dueAt="2026-12-25T10:00:00Z")
    await create(api, "undated", priority="high")
    await create(api, "sooner", priority="medium", dueAt="2026-12-20T10:00:00Z")

    assert await titles(api, sort="due_at:asc") == ["sooner", "later", "undated"]
    assert await titles(api, sort="due_at:desc") == ["later", "sooner", "undated"]
    assert await titles(api, sort="priority:desc") == ["undated", "sooner", "later"]
    assert await titles(api) == ["sooner", "undated", "later"]  # default: newest first


async def test_pagination(api: httpx.AsyncClient) -> None:
    for day in range(10, 15):
        await create(api, f"task {day}", dueAt=f"2026-12-{day}T10:00:00Z")

    response = await api.get(
        TASKS, params={"sort": "due_at:asc", "limit": 2, "page": 3}, headers=ALICE
    )
    body = response.json()
    assert [t["title"] for t in body["items"]] == ["task 14"]
    assert (body["total"], body["page"], body["limit"], body["totalPages"]) == (5, 3, 2, 3)


async def test_only_visible_tasks_are_listed(api: httpx.AsyncClient) -> None:
    await create(api, "family task")
    await create(api, "alice private", visibility="private")
    await create(api, "bob's private", visibility="private", assigneeId=str(BOB_ID))

    assert await titles(api, headers=BOB, sort="created_at:asc") == ["family task", "bob's private"]
    assert await titles(api, headers=auth(uuid.uuid4(), uuid.uuid4())) == []


@pytest.mark.parametrize(
    "params",
    [{"sort": "title:asc"}, {"sort": "due_at"}, {"page": 0}, {"limit": 101}, {"status": "x"}],
)
async def test_invalid_query(api: httpx.AsyncClient, params: dict) -> None:
    response = await api.get(TASKS, params=params, headers=ALICE)
    assert response.status_code == 422
