import uuid

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.services import sync
from famtasks_common.events import EventEnvelope
from tests.conftest import auth

COMMENTS = "/api/collab/comments"
FAMILY = uuid.uuid4()
ADMIN_ID, ALICE_ID, BOB_ID = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
ADMIN = auth(ADMIN_ID, FAMILY, "admin")
ALICE = auth(ALICE_ID, FAMILY)
BOB = auth(BOB_ID, FAMILY)
TASK_ID, PRIVATE_ID = uuid.uuid4(), uuid.uuid4()


@pytest.fixture(autouse=True)
async def family(sessions: async_sessionmaker[AsyncSession]) -> None:
    async with sessions() as session:
        for user_id, name in [(ALICE_ID, "Alice"), (BOB_ID, "Bob")]:
            await sync.save_user(session, user_id, name)
        for task_id, visibility in [(TASK_ID, "family"), (PRIVATE_ID, "private")]:
            payload = {
                "task_id": str(task_id),
                "title": "Buy milk",
                "visibility": visibility,
                "created_by": str(ALICE_ID),
                "assignee_id": None,
                "version": 1,
            }
            await sync.save_task(session, FAMILY, payload)
        await session.commit()


async def comment(
    api: httpx.AsyncClient, body: str = "On it", headers: dict[str, str] = ALICE
) -> dict:
    response = await api.post(
        COMMENTS, json={"taskId": str(TASK_ID), "body": body}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_create_and_list(api: httpx.AsyncClient, events: list[EventEnvelope]) -> None:
    first = await comment(api, "  On it  ")
    await comment(api, "Thanks", headers=BOB)

    assert (first["body"], first["authorName"], first["editedAt"]) == ("On it", "Alice", None)
    assert first["taskId"] == str(TASK_ID) and first["familyId"] == str(FAMILY)
    response = await api.get(COMMENTS, params={"taskId": str(TASK_ID)}, headers=BOB)
    assert [(c["authorName"], c["body"]) for c in response.json()] == [
        ("Alice", "On it"),
        ("Bob", "Thanks"),
    ]

    [published, _] = events
    assert (published.type, published.family_id) == ("comment.created", FAMILY)
    assert published.model_dump(mode="json")["payload"] == {
        "comment_id": first["id"],
        "task_id": str(TASK_ID),
        "author_id": str(ALICE_ID),
    }


async def test_hidden_or_unknown_task_is_404(api: httpx.AsyncClient) -> None:
    private = {"taskId": str(PRIVATE_ID), "body": "x"}
    assert (await api.post(COMMENTS, json=private, headers=BOB)).status_code == 404
    assert (await api.post(COMMENTS, json=private, headers=ALICE)).status_code == 201
    unknown = {"taskId": str(uuid.uuid4())}
    assert (await api.get(COMMENTS, params=unknown, headers=ALICE)).status_code == 404
    other_family = auth(uuid.uuid4(), uuid.uuid4())
    params = {"taskId": str(TASK_ID)}
    assert (await api.get(COMMENTS, params=params, headers=other_family)).status_code == 404


async def test_only_the_author_edits(api: httpx.AsyncClient) -> None:
    url = f"{COMMENTS}/{(await comment(api))['id']}"
    assert (await api.patch(url, json={"body": "mine"}, headers=BOB)).status_code == 403
    assert (await api.patch(url, json={"body": "mine"}, headers=ADMIN)).status_code == 403

    edited = (await api.patch(url, json={"body": "Done"}, headers=ALICE)).json()
    assert edited["body"] == "Done" and edited["editedAt"] is not None
    assert (await api.patch(url, json={"body": " "}, headers=ALICE)).status_code == 422


async def test_author_or_admin_deletes(api: httpx.AsyncClient) -> None:
    first, second = await comment(api), await comment(api)
    assert (await api.delete(f"{COMMENTS}/{first['id']}", headers=BOB)).status_code == 403
    assert (await api.delete(f"{COMMENTS}/{first['id']}", headers=ALICE)).status_code == 204
    assert (await api.delete(f"{COMMENTS}/{second['id']}", headers=ADMIN)).status_code == 204
    response = await api.get(COMMENTS, params={"taskId": str(TASK_ID)}, headers=ALICE)
    assert response.json() == []


async def test_changes_are_sent_to_who_sees_the_task(
    api: httpx.AsyncClient, sent: list[tuple[str, dict, set | None]]
) -> None:
    first = await comment(api)
    url = f"{COMMENTS}/{first['id']}"
    await api.patch(url, json={"body": "Done"}, headers=ALICE)
    await api.delete(url, headers=ALICE)
    private = {"taskId": str(PRIVATE_ID), "body": "secret"}
    await api.post(COMMENTS, json=private, headers=ALICE)

    [(added, data, only), (updated, edited, _), (deleted, gone, _), (_, _, private_only)] = sent
    assert (added, data, only) == ("comment.added", first, None)
    assert (updated, edited["body"]) == ("comment.updated", "Done")
    assert (deleted, gone) == ("comment.deleted", {"id": first["id"], "taskId": str(TASK_ID)})
    assert private_only == {ALICE_ID}  # the creator; the private task has no assignee
