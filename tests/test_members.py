from __future__ import annotations

from tests.helpers import auth, create_family, invite_and_accept


def _member_id(client, owner, fid, user_id) -> int:
    members = client.get(f"/families/{fid}/members", headers=auth(owner)).json()
    return next(m["id"] for m in members if m["user_id"] == user_id)


def test_cannot_remove_last_owner(client, make_user):
    owner = make_user("Owner")
    fid = create_family(client, owner)
    mid = _member_id(client, owner, fid, owner["id"])

    r = client.delete(f"/families/{fid}/members/{mid}", headers=auth(owner))
    assert r.status_code == 400


def test_cannot_demote_last_owner(client, make_user):
    owner = make_user("Owner")
    fid = create_family(client, owner)
    mid = _member_id(client, owner, fid, owner["id"])

    r = client.patch(
        f"/families/{fid}/members/{mid}",
        json={"role": "ADULT"},
        headers=auth(owner),
    )
    assert r.status_code == 400


def test_transfer_ownership_then_demote(client, make_user):
    owner = make_user("Owner")
    other = make_user("Other")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, other, "ADULT")

    other_mid = _member_id(client, owner, fid, other["id"])
    owner_mid = _member_id(client, owner, fid, owner["id"])

    # Повышаем второго до OWNER (transfer ownership).
    up = client.patch(
        f"/families/{fid}/members/{other_mid}",
        json={"role": "OWNER"},
        headers=auth(owner),
    )
    assert up.status_code == 200

    # Теперь можно понизить исходного владельца.
    down = client.patch(
        f"/families/{fid}/members/{owner_mid}",
        json={"role": "ADULT"},
        headers=auth(other),
    )
    assert down.status_code == 200
    assert down.json()["role"] == "ADULT"


def test_owner_can_remove_regular_member(client, make_user):
    owner = make_user("Owner")
    member = make_user("Member")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, member, "ADULT")
    mid = _member_id(client, owner, fid, member["id"])

    r = client.delete(f"/families/{fid}/members/{mid}", headers=auth(owner))
    assert r.status_code == 204

    members = client.get(f"/families/{fid}/members", headers=auth(owner)).json()
    assert member["id"] not in {m["user_id"] for m in members}
