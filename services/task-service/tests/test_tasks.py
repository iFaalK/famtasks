import uuid

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tests.conftest import auth, join

TASKS = "/api/tasks"
FAMILY = uuid.uuid4()
ADMIN_ID, ALICE_ID, BOB_ID = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
ADMIN = auth(ADMIN_ID, FAMILY, "admin")
ALICE = auth(ALICE_ID, FAMILY)
BOB = auth(BOB_ID, FAMILY)


@pytest.fixture(autouse=True)
async def members(sessions: async_sessionmaker[AsyncSession]) -> None:
    await join(sessions, FAMILY, ADMIN_ID, ALICE_ID, BOB_ID)


async def create(api: httpx.AsyncClient, headers: dict[str, str] = ALICE, **body: object) -> dict:
    response = await api.post(TASKS, json={"title": "Buy milk", **body}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def test_create_and_get(api: httpx.AsyncClient) -> None:
    label = (
        await api.post(
            "/api/tasks/labels", json={"name": "shop", "color": "#123456"}, headers=ALICE
        )
    ).json()
    task = await create(
        api,
        title=" Buy milk ",
        description="  ",
        priority="high",
        dueAt="2026-12-20T18:00:00Z",
        assigneeId=str(BOB_ID),
        labelIds=[label["id"]],
    )
    assert task["title"] == "Buy milk"
    assert task["description"] is None
    assert task["status"] == "todo" and task["priority"] == "high"
    assert task["visibility"] == "family"
    assert task["createdBy"] == str(ALICE_ID) and task["assigneeId"] == str(BOB_ID)
    assert task["familyId"] == str(FAMILY)
    assert task["version"] == 1 and task["completedAt"] is None
    assert [lbl["name"] for lbl in task["labels"]] == ["shop"]

    response = await api.get(f"{TASKS}/{task['id']}", headers=BOB)
    assert response.status_code == 200
    assert response.json() == task


async def test_create_validates(api: httpx.AsyncClient) -> None:
    for bad in ({"title": " "}, {"priority": "urgent"}, {"visibility": "public"}):
        response = await api.post(TASKS, json={"title": "x", **bad}, headers=ALICE)
        assert response.status_code == 422, bad
    response = await api.post(
        TASKS, json={"title": "x", "labelIds": [str(uuid.uuid4())]}, headers=ALICE
    )
    assert response.status_code == 422
    assert response.json()["error"]["message"] == "Unknown label"


async def test_other_family_cannot_see_task(api: httpx.AsyncClient) -> None:
    task = await create(api)
    outsider = auth(uuid.uuid4(), uuid.uuid4(), "admin")
    assert (await api.get(f"{TASKS}/{task['id']}", headers=outsider)).status_code == 404


async def test_private_task_is_seen_by_creator_and_assignee_only(api: httpx.AsyncClient) -> None:
    task = await create(api, visibility="private", assigneeId=str(BOB_ID))
    url = f"{TASKS}/{task['id']}"
    assert (await api.get(url, headers=ALICE)).status_code == 200
    assert (await api.get(url, headers=BOB)).status_code == 200
    assert (await api.get(url, headers=ADMIN)).status_code == 404


async def test_update(api: httpx.AsyncClient) -> None:
    task = await create(api, description="2 litres", dueAt="2026-12-20T18:00:00Z")
    url = f"{TASKS}/{task['id']}"

    response = await api.patch(
        url, json={"title": "Buy oat milk", "dueAt": None, "version": 1}, headers=ALICE
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["title"] == "Buy oat milk"
    assert updated["dueAt"] is None
    assert updated["description"] == "2 litres"  # absent from the body: unchanged
    assert updated["version"] == 2

    response = await api.patch(url, json={"title": None, "version": 2}, headers=ALICE)
    assert response.status_code == 422


async def test_update_with_stale_version(api: httpx.AsyncClient) -> None:
    task = await create(api)
    url = f"{TASKS}/{task['id']}"
    assert (await api.patch(url, json={"title": "A", "version": 1}, headers=ALICE)).is_success
    response = await api.patch(url, json={"title": "B", "version": 1}, headers=ALICE)
    assert response.status_code == 409
    assert (await api.get(url, headers=ALICE)).json()["title"] == "A"


async def test_label_change_bumps_version(api: httpx.AsyncClient) -> None:
    label = (
        await api.post(
            "/api/tasks/labels", json={"name": "home", "color": "#123456"}, headers=ALICE
        )
    ).json()
    task = await create(api)
    response = await api.patch(
        f"{TASKS}/{task['id']}", json={"labelIds": [label["id"]], "version": 1}, headers=ALICE
    )
    assert response.json()["version"] == 2
    assert [lbl["id"] for lbl in response.json()["labels"]] == [label["id"]]


async def test_status_and_completion(api: httpx.AsyncClient) -> None:
    task = await create(api)
    url = f"{TASKS}/{task['id']}"

    done = (await api.post(f"{url}/complete", headers=ALICE)).json()
    assert done["status"] == "done" and done["completedAt"] is not None

    response = await api.patch(f"{url}/status", json={"status": "abandoned"}, headers=ALICE)
    assert response.status_code == 200
    assert response.json()["status"] == "abandoned"
    assert response.json()["completedAt"] is None
    assert response.json()["version"] == 3


async def test_assign(api: httpx.AsyncClient) -> None:
    task = await create(api)
    url = f"{TASKS}/{task['id']}/assign"
    response = await api.post(url, json={"assigneeId": str(BOB_ID)}, headers=ALICE)
    assert response.json()["assigneeId"] == str(BOB_ID)
    response = await api.post(url, json={"assigneeId": None}, headers=ALICE)
    assert response.json()["assigneeId"] is None


async def test_change_permissions(api: httpx.AsyncClient) -> None:
    task = await create(api)
    url = f"{TASKS}/{task['id']}"

    # Bob is neither the creator, the assignee nor an admin.
    assert (await api.patch(url, json={"title": "x", "version": 1}, headers=BOB)).status_code == 403
    assert (await api.post(f"{url}/complete", headers=BOB)).status_code == 403
    assert (
        await api.post(f"{url}/assign", json={"assigneeId": None}, headers=BOB)
    ).status_code == 403

    # Once assigned, Bob can change it; an admin always can.
    await api.post(f"{url}/assign", json={"assigneeId": str(BOB_ID)}, headers=ALICE)
    assert (await api.post(f"{url}/complete", headers=BOB)).status_code == 200
    response = await api.patch(f"{url}/status", json={"status": "todo"}, headers=ADMIN)
    assert response.status_code == 200


async def test_delete_permissions(api: httpx.AsyncClient) -> None:
    task = await create(api, assigneeId=str(BOB_ID))
    url = f"{TASKS}/{task['id']}"
    assert (await api.delete(url, headers=BOB)).status_code == 403  # the assignee cannot
    assert (await api.delete(url, headers=ADMIN)).status_code == 204
    assert (await api.get(url, headers=ALICE)).status_code == 404

    task = await create(api)
    assert (await api.delete(f"{TASKS}/{task['id']}", headers=ALICE)).status_code == 204
