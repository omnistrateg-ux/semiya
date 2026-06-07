from __future__ import annotations

from tests.helpers import auth


def test_create_family_sets_creator_as_owner(client, make_user):
    owner = make_user("Owner")
    r = client.post("/families", json={"name": "Семья"}, headers=auth(owner))
    assert r.status_code == 201, r.text
    family = r.json()
    assert family["name"] == "Семья"
    assert family["created_by"] == owner["id"]

    members = client.get(
        f"/families/{family['id']}/members", headers=auth(owner)
    ).json()
    assert len(members) == 1
    assert members[0]["user_id"] == owner["id"]
    assert members[0]["role"] == "OWNER"


def test_get_foreign_family_returns_404(client, make_user):
    owner = make_user("Owner")
    outsider = make_user("Outsider")
    fid = client.post(
        "/families", json={"name": "A"}, headers=auth(owner)
    ).json()["id"]

    r = client.get(f"/families/{fid}", headers=auth(outsider))
    assert r.status_code == 404


def test_list_families_only_own(client, make_user):
    u = make_user("U")
    client.post("/families", json={"name": "F1"}, headers=auth(u))
    client.post("/families", json={"name": "F2"}, headers=auth(u))
    r = client.get("/families", headers=auth(u))
    assert r.status_code == 200
    names = {f["name"] for f in r.json()}
    assert {"F1", "F2"} <= names
