from __future__ import annotations

from tests.helpers import auth, create_family, invite_and_accept


def test_idor_safety_event_blocked(client, make_user):
    owner = make_user("Owner")
    adult = make_user("Adult")
    outsider = make_user("Outsider")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, adult, "ADULT")

    eid = client.post(
        f"/families/{fid}/safety/sos", json={}, headers=auth(adult)
    ).json()["id"]

    # Чужой пользователь не может ack/resolve/cancel чужое событие -> 404.
    assert client.post(f"/safety-events/{eid}/ack", headers=auth(outsider)).status_code == 404
    assert client.post(f"/safety-events/{eid}/resolve", headers=auth(outsider)).status_code == 404
    assert client.post(f"/safety-events/{eid}/cancel", headers=auth(outsider)).status_code == 404


def test_idor_notification_blocked(client, make_user):
    owner = make_user("Owner")
    adult = make_user("Adult")
    outsider = make_user("Outsider")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, adult, "ADULT")

    # SOS от adult -> уведомление получает owner.
    client.post(f"/families/{fid}/safety/sos", json={}, headers=auth(adult))
    notif_id = client.get("/notifications", headers=auth(owner)).json()["items"][0]["id"]

    # Чужой не может пометить прочитанным уведомление owner -> 404.
    r = client.post(f"/notifications/{notif_id}/read", headers=auth(outsider))
    assert r.status_code == 404

    # Владелец уведомления — может.
    ok = client.post(f"/notifications/{notif_id}/read", headers=auth(owner))
    assert ok.status_code == 200
    assert ok.json()["read_at"] is not None
