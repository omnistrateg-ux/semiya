from __future__ import annotations

import pytest

from app.modules.family_push import service as push_service
from app.modules.family_push.sender import PushGone, set_push_sender
from tests.helpers import auth, create_family, invite_and_accept


class RecordingPushSender:
    def __init__(self, gone_endpoints: set[str] | None = None) -> None:
        self.sent: list[dict] = []
        self.gone = gone_endpoints or set()

    def send(self, *, subscription: dict, payload: dict) -> None:
        if subscription["endpoint"] in self.gone:
            raise PushGone()
        self.sent.append({"subscription": subscription, "payload": payload})


@pytest.fixture()
def pushbox():
    sender = RecordingPushSender()
    set_push_sender(sender)
    yield sender
    set_push_sender(None)


def _sub(client, user, endpoint="https://push.example/abc"):
    return client.post(
        "/push/subscribe",
        json={"endpoint": endpoint, "keys": {"p256dh": "k", "auth": "a"}},
        headers=auth(user),
    )


# ----------------------------------------------------------- subscribe API ---
def test_vapid_public_key_endpoint(client):
    r = client.get("/push/vapid-public-key")
    assert r.status_code == 200
    assert "public_key" in r.json()  # None в тестах (VAPID не настроен)


def test_subscribe_and_unsubscribe(client, make_user):
    user = make_user("Подписчик")
    assert _sub(client, user).status_code == 204
    # Повторная подписка тем же endpoint не плодит дубликатов (upsert).
    assert _sub(client, user).status_code == 204
    r = client.post(
        "/push/unsubscribe",
        json={"endpoint": "https://push.example/abc"},
        headers=auth(user),
    )
    assert r.status_code == 204


def test_subscribe_requires_auth(client):
    r = client.post(
        "/push/subscribe",
        json={"endpoint": "https://x/y", "keys": {"p256dh": "k", "auth": "a"}},
    )
    assert r.status_code == 401


# --------------------------------------------------------- push on events ----
def test_sos_sends_push_to_managers(client, make_user, pushbox):
    owner = make_user("Owner")
    child = make_user("Child")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, child, "CHILD")
    _sub(client, owner, endpoint="https://push.example/owner")

    client.post(
        f"/families/{fid}/safety/sos", json={"note": "SOS!"}, headers=auth(child)
    )
    assert len(pushbox.sent) == 1
    assert pushbox.sent[0]["subscription"]["endpoint"] == "https://push.example/owner"
    assert "SOS" in pushbox.sent[0]["payload"]["title"]


def test_initiator_does_not_get_own_sos_push(client, make_user, pushbox):
    owner = make_user("Owner")
    child = make_user("Child")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, child, "CHILD")
    _sub(client, child, endpoint="https://push.example/child")

    client.post(f"/families/{fid}/safety/sos", json={}, headers=auth(child))
    # Инициатор не получает push о собственном SOS.
    endpoints = [s["subscription"]["endpoint"] for s in pushbox.sent]
    assert "https://push.example/child" not in endpoints


def test_message_sends_push_to_others(client, make_user, pushbox):
    owner = make_user("Owner")
    member = make_user("Member")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, member, "ADULT")
    _sub(client, member, endpoint="https://push.example/member")

    client.post(
        f"/families/{fid}/messages", json={"body": "Привет!"}, headers=auth(owner)
    )
    assert len(pushbox.sent) == 1
    assert pushbox.sent[0]["payload"]["body"] == "Привет!"


def test_dead_subscription_removed(client, make_user):
    from app.core.database import SessionLocal
    from app.models.push import PushSubscription

    owner = make_user("Owner")
    member = make_user("Member")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, member, "ADULT")
    _sub(client, member, endpoint="https://push.example/dead")

    # Sender, считающий эту подписку «мёртвой» (410) — она должна удалиться.
    set_push_sender(RecordingPushSender(gone_endpoints={"https://push.example/dead"}))
    try:
        client.post(
            f"/families/{fid}/messages", json={"body": "тест"}, headers=auth(owner)
        )
    finally:
        set_push_sender(None)

    with SessionLocal() as db:
        left = db.query(PushSubscription).filter(
            PushSubscription.endpoint == "https://push.example/dead"
        ).count()
    assert left == 0
