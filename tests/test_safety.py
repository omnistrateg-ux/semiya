from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal
from app.models.enums import ConversationKind, MessageType
from app.models.messaging import Conversation, Message
from tests.helpers import auth, create_family, invite_and_accept


def _notifications(client, user):
    return client.get("/notifications", headers=auth(user)).json()["items"]


def test_sos_creates_event_system_message_and_notifications(client, make_user):
    owner = make_user("Owner")
    adult = make_user("Adult")
    child = make_user("Child")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, adult, "ADULT")
    invite_and_accept(client, owner, fid, child, "CHILD")

    # SOS инициирует CHILD.
    r = client.post(f"/families/{fid}/safety/sos", json={}, headers=auth(child))
    assert r.status_code == 201, r.text
    assert r.json()["type"] == "SOS"
    assert r.json()["status"] == "ACTIVE"

    # Системное сообщение в чате.
    msgs = client.get(f"/families/{fid}/messages", headers=auth(owner)).json()["items"]
    system = [m for m in msgs if m["type"] == "SYSTEM" and "SOS" in m["body"]]
    assert len(system) >= 1

    # Уведомления у OWNER и ADULT, но НЕ у инициатора (CHILD).
    owner_notifs = [n for n in _notifications(client, owner) if n["type"] == "SOS"]
    adult_notifs = [n for n in _notifications(client, adult) if n["type"] == "SOS"]
    child_notifs = [n for n in _notifications(client, child) if n["type"] == "SOS"]
    assert len(owner_notifs) == 1
    assert len(adult_notifs) == 1
    assert len(child_notifs) == 0


def test_sos_idempotent_by_dedup_key(client, make_user):
    owner = make_user("Owner")
    adult = make_user("Adult")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, adult, "ADULT")

    r1 = client.post(
        f"/families/{fid}/safety/sos",
        json={"dedup_key": "k-1"},
        headers=auth(adult),
    )
    r2 = client.post(
        f"/families/{fid}/safety/sos",
        json={"dedup_key": "k-1"},
        headers=auth(adult),
    )
    assert r1.json()["id"] == r2.json()["id"]

    events = client.get(
        f"/families/{fid}/safety-events", headers=auth(owner)
    ).json()["items"]
    sos = [e for e in events if e["type"] == "SOS"]
    assert len(sos) == 1


def test_owner_can_ack_and_resolve(client, make_user):
    owner = make_user("Owner")
    adult = make_user("Adult")
    fid = create_family(client, owner)
    invite_and_accept(client, owner, fid, adult, "ADULT")

    eid = client.post(
        f"/families/{fid}/safety/sos", json={}, headers=auth(adult)
    ).json()["id"]

    ack = client.post(f"/safety-events/{eid}/ack", headers=auth(owner))
    assert ack.status_code == 200
    assert ack.json()["status"] == "ACKED"

    res = client.post(f"/safety-events/{eid}/resolve", headers=auth(owner))
    assert res.status_code == 200
    assert res.json()["status"] == "RESOLVED"


def test_message_with_foreign_conversation_rejected(client, make_user):
    """DB-level: message.family_id должен совпадать с conversation.family_id."""
    owner_a = make_user("OwnerA")
    owner_b = make_user("OwnerB")
    fid_a = create_family(client, owner_a, "A")
    fid_b = create_family(client, owner_b, "B")

    with SessionLocal() as db:
        conv_b = (
            db.query(Conversation)
            .filter(
                Conversation.family_id == fid_b,
                Conversation.kind == ConversationKind.MAIN,
            )
            .one()
        )
        # family_id = A, но conversation принадлежит семье B -> нарушение составного FK.
        bad = Message(
            family_id=fid_a,
            conversation_id=conv_b.id,
            sender_id=owner_a["id"],
            type=MessageType.TEXT,
            body="injection",
        )
        db.add(bad)
        with pytest.raises(IntegrityError):
            db.commit()
