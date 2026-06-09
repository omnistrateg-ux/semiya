from __future__ import annotations

from tests.helpers import auth, create_family, invite_and_accept


def _create_invite(client, owner, fid, role="ADULT") -> dict:
    r = client.post(
        f"/families/{fid}/invites", json={"role": role}, headers=auth(owner)
    )
    assert r.status_code == 201, r.text
    return r.json()


# ------------------------------------------------------------- list invites ---
def test_list_invites_shows_pending(client, make_user):
    owner = make_user("Owner")
    fid = create_family(client, owner)
    inv = _create_invite(client, owner, fid)

    r = client.get(f"/families/{fid}/invites", headers=auth(owner))
    assert r.status_code == 200
    items = r.json()
    assert [i["id"] for i in items] == [inv["id"]]
    assert items[0]["status"] == "PENDING"


def test_accepted_invite_disappears_from_list(client, make_user):
    owner = make_user("Owner")
    joiner = make_user("Joiner")
    fid = create_family(client, owner)
    code = _create_invite(client, owner, fid)["code"]
    client.post(f"/family-invites/{code}/accept", headers=auth(joiner))

    r = client.get(f"/families/{fid}/invites", headers=auth(owner))
    assert r.json() == []


def test_child_cannot_list_invites(client, make_user):
    owner = make_user("Owner")
    child = make_user("Child")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, child, "CHILD")

    r = client.get(f"/families/{fid}/invites", headers=auth(child))
    assert r.status_code == 403


# ------------------------------------------------------------ revoke invite ---
def test_revoke_invite_blocks_acceptance(client, make_user):
    owner = make_user("Owner")
    joiner = make_user("Joiner")
    fid = create_family(client, owner)
    inv = _create_invite(client, owner, fid)

    r = client.delete(
        f"/families/{fid}/invites/{inv['id']}", headers=auth(owner)
    )
    assert r.status_code == 204

    # Отозванный код больше не принять.
    acc = client.post(f"/family-invites/{inv['code']}/accept", headers=auth(joiner))
    assert acc.status_code in (400, 409)
    # И его нет в списке активных.
    assert client.get(f"/families/{fid}/invites", headers=auth(owner)).json() == []


def test_revoke_foreign_invite_404(client, make_user):
    owner1 = make_user("Owner1")
    owner2 = make_user("Owner2")
    fid1 = create_family(client, owner1)
    fid2 = create_family(client, owner2)
    inv = _create_invite(client, owner1, fid1)

    # Чужой владелец не видит приглашение другой семьи.
    r = client.delete(
        f"/families/{fid2}/invites/{inv['id']}", headers=auth(owner2)
    )
    assert r.status_code == 404


def test_child_cannot_revoke(client, make_user):
    owner = make_user("Owner")
    child = make_user("Child")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, child, "CHILD")
    inv = _create_invite(client, owner, fid)

    r = client.delete(
        f"/families/{fid}/invites/{inv['id']}", headers=auth(child)
    )
    assert r.status_code == 403


# ------------------------------------------------------------- leave family ---
def test_member_can_leave(client, make_user):
    owner = make_user("Owner")
    adult = make_user("Adult")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, adult, "ADULT")

    r = client.post(f"/families/{fid}/leave", headers=auth(adult))
    assert r.status_code == 204

    # После выхода не видит семью (404 для чужих/несуществующих).
    assert client.get(f"/families/{fid}/members", headers=auth(adult)).status_code == 404
    # Остался только владелец.
    members = client.get(f"/families/{fid}/members", headers=auth(owner)).json()
    assert {m["user_id"] for m in members} == {owner["id"]}


def test_last_owner_cannot_leave(client, make_user):
    owner = make_user("Owner")
    fid = create_family(client, owner)

    r = client.post(f"/families/{fid}/leave", headers=auth(owner))
    assert r.status_code == 400


def test_owner_can_leave_after_transfer(client, make_user):
    owner = make_user("Owner")
    heir = make_user("Heir")
    fid = create_family(client, owner)
    member = invite_and_accept(client, owner, fid, heir, "ADULT")

    # Передаём владение наследнику.
    client.patch(
        f"/families/{fid}/members/{member['id']}",
        json={"role": "OWNER"},
        headers=auth(owner),
    )
    # Теперь прежний владелец может выйти.
    r = client.post(f"/families/{fid}/leave", headers=auth(owner))
    assert r.status_code == 204
