from __future__ import annotations

from datetime import timedelta

from app.core.database import SessionLocal
from app.core.timeutils import utcnow
from app.models.enums import InviteStatus
from app.models.family import FamilyInvite
from tests.helpers import auth, create_family


def _create_invite(client, owner, fid, role="ADULT") -> str:
    r = client.post(
        f"/families/{fid}/invites", json={"role": role}, headers=auth(owner)
    )
    assert r.status_code == 201, r.text
    return r.json()["code"]


def test_invite_accept_adds_member(client, make_user):
    owner = make_user("Owner")
    joiner = make_user("Joiner")
    fid = create_family(client, owner)
    code = _create_invite(client, owner, fid)

    r = client.post(f"/family-invites/{code}/accept", headers=auth(joiner))
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "ADULT"

    members = client.get(f"/families/{fid}/members", headers=auth(owner)).json()
    assert {m["user_id"] for m in members} == {owner["id"], joiner["id"]}


def test_used_invite_blocked(client, make_user):
    owner = make_user("Owner")
    a = make_user("A")
    b = make_user("B")
    fid = create_family(client, owner)
    code = _create_invite(client, owner, fid)

    assert client.post(f"/family-invites/{code}/accept", headers=auth(a)).status_code == 200
    second = client.post(f"/family-invites/{code}/accept", headers=auth(b))
    assert second.status_code in (400, 409)


def test_expired_invite_blocked(client, make_user):
    owner = make_user("Owner")
    joiner = make_user("Joiner")
    fid = create_family(client, owner)
    code = _create_invite(client, owner, fid)

    # Делаем приглашение просроченным напрямую в БД.
    with SessionLocal() as db:
        inv = db.query(FamilyInvite).filter(FamilyInvite.code == code).one()
        inv.expires_at = utcnow() - timedelta(hours=1)
        db.commit()

    r = client.post(f"/family-invites/{code}/accept", headers=auth(joiner))
    assert r.status_code == 400


def test_revoked_invite_blocked(client, make_user):
    owner = make_user("Owner")
    joiner = make_user("Joiner")
    fid = create_family(client, owner)
    code = _create_invite(client, owner, fid)

    with SessionLocal() as db:
        inv = db.query(FamilyInvite).filter(FamilyInvite.code == code).one()
        inv.status = InviteStatus.REVOKED
        db.commit()

    r = client.post(f"/family-invites/{code}/accept", headers=auth(joiner))
    assert r.status_code in (400, 409)


def test_invite_cannot_grant_owner(client, make_user):
    owner = make_user("Owner")
    fid = create_family(client, owner)
    r = client.post(
        f"/families/{fid}/invites", json={"role": "OWNER"}, headers=auth(owner)
    )
    assert r.status_code == 400
