from __future__ import annotations

from tests.helpers import auth, create_family, invite_and_accept


def test_non_member_cannot_read_or_write_messages(client, make_user):
    owner = make_user("Owner")
    outsider = make_user("Outsider")
    fid = create_family(client, owner)

    # Чтение чужого чата -> 404 (приватность).
    assert client.get(f"/families/{fid}/messages", headers=auth(outsider)).status_code == 404
    # Запись в чужой чат -> 404.
    w = client.post(
        f"/families/{fid}/messages", json={"body": "hi"}, headers=auth(outsider)
    )
    assert w.status_code == 404


def test_member_can_read_and_write_messages(client, make_user):
    owner = make_user("Owner")
    adult = make_user("Adult")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, adult, "ADULT")

    w = client.post(
        f"/families/{fid}/messages", json={"body": "привет"}, headers=auth(adult)
    )
    assert w.status_code == 201, w.text

    r = client.get(f"/families/{fid}/messages", headers=auth(adult))
    assert r.status_code == 200
    bodies = [m["body"] for m in r.json()["items"]]
    assert "привет" in bodies


def test_child_and_elder_cannot_manage(client, make_user):
    owner = make_user("Owner")
    child = make_user("Child")
    elder = make_user("Elder")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, child, "CHILD")
    invite_and_accept(client, owner, fid, elder, "ELDER")

    # Не могут создавать приглашения.
    assert client.post(
        f"/families/{fid}/invites", json={"role": "ADULT"}, headers=auth(child)
    ).status_code == 403
    assert client.post(
        f"/families/{fid}/invites", json={"role": "ADULT"}, headers=auth(elder)
    ).status_code == 403


def test_child_cannot_ack_or_resolve(client, make_user):
    owner = make_user("Owner")
    child = make_user("Child")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, child, "CHILD")

    event = client.post(
        f"/families/{fid}/safety/sos", json={}, headers=auth(child)
    ).json()
    eid = event["id"]

    assert client.post(f"/safety-events/{eid}/ack", headers=auth(child)).status_code == 403
    assert client.post(f"/safety-events/{eid}/resolve", headers=auth(child)).status_code == 403


def test_child_can_cancel_own_sos(client, make_user):
    owner = make_user("Owner")
    child = make_user("Child")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, child, "CHILD")

    event = client.post(
        f"/families/{fid}/safety/sos", json={}, headers=auth(child)
    ).json()
    r = client.post(f"/safety-events/{event['id']}/cancel", headers=auth(child))
    assert r.status_code == 200
    assert r.json()["status"] == "CANCELLED"
