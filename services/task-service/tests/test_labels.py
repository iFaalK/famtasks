import uuid

import httpx

from tests.conftest import auth

LABELS = "/api/tasks/labels"
FAMILY = uuid.uuid4()
ALICE = auth(uuid.uuid4(), FAMILY)


async def test_label_crud(api: httpx.AsyncClient) -> None:
    response = await api.post(LABELS, json={"name": " shop ", "color": "#6d28d9"}, headers=ALICE)
    assert response.status_code == 201
    label = response.json()
    assert label["name"] == "shop" and label["familyId"] == str(FAMILY)

    await api.post(LABELS, json={"name": "home", "color": "#000000"}, headers=ALICE)
    names = [lbl["name"] for lbl in (await api.get(LABELS, headers=ALICE)).json()]
    assert names == ["home", "shop"]

    assert (await api.delete(f"{LABELS}/{label['id']}", headers=ALICE)).status_code == 204
    names = [lbl["name"] for lbl in (await api.get(LABELS, headers=ALICE)).json()]
    assert names == ["home"]


async def test_label_rules(api: httpx.AsyncClient) -> None:
    body = {"name": "shop", "color": "#6d28d9"}
    label = (await api.post(LABELS, json=body, headers=ALICE)).json()
    assert (await api.post(LABELS, json=body, headers=ALICE)).status_code == 409
    bad_color = {"name": "x", "color": "red"}
    assert (await api.post(LABELS, json=bad_color, headers=ALICE)).status_code == 422

    # Another family sees none of them and cannot delete them.
    other = auth(uuid.uuid4(), uuid.uuid4())
    assert (await api.get(LABELS, headers=other)).json() == []
    assert (await api.delete(f"{LABELS}/{label['id']}", headers=other)).status_code == 404
    # The same name is fine in another family.
    assert (await api.post(LABELS, json=body, headers=other)).status_code == 201
