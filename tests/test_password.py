from __future__ import annotations

import re
from datetime import timedelta

import pytest

from app.core.timeutils import utcnow
from app.modules.family_email.sender import set_email_sender
from tests.helpers import auth


class RecordingEmailSender:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    def send(self, *, to: str, subject: str, body: str) -> None:
        self.sent.append({"to": to, "subject": subject, "body": body})


@pytest.fixture()
def mailbox():
    sender = RecordingEmailSender()
    set_email_sender(sender)
    yield sender
    set_email_sender(None)


def _extract_token(body: str) -> str:
    match = re.search(r"\?reset=([\w\-]+)", body)
    assert match, body
    return match.group(1)


# ------------------------------------------------------------ change password
def test_change_password_flow(client, make_user):
    user = make_user("Смена Пароля")

    # Неверный текущий пароль.
    r = client.post(
        "/auth/change-password",
        json={"current_password": "wrong-password", "new_password": "newpass123"},
        headers=auth(user),
    )
    assert r.status_code == 400

    # Успешная смена.
    r = client.post(
        "/auth/change-password",
        json={"current_password": "password123", "new_password": "newpass123"},
        headers=auth(user),
    )
    assert r.status_code == 204

    # Старый пароль больше не работает, новый — работает.
    r = client.post(
        "/auth/login", json={"email": user["email"], "password": "password123"}
    )
    assert r.status_code == 401
    r = client.post(
        "/auth/login", json={"email": user["email"], "password": "newpass123"}
    )
    assert r.status_code == 200


def test_change_password_requires_auth(client):
    r = client.post(
        "/auth/change-password",
        json={"current_password": "x" * 8, "new_password": "y" * 8},
    )
    assert r.status_code == 401


# ------------------------------------------------------------- reset by email
def test_forgot_password_unknown_email_is_silent(client, mailbox):
    r = client.post("/auth/forgot-password", json={"email": "ghost@example.com"})
    assert r.status_code == 204
    assert mailbox.sent == []


def test_reset_password_flow(client, make_user, mailbox):
    user = make_user("Сброс Пароля")

    r = client.post("/auth/forgot-password", json={"email": user["email"]})
    assert r.status_code == 204
    assert len(mailbox.sent) == 1
    assert mailbox.sent[0]["to"] == user["email"]
    token = _extract_token(mailbox.sent[0]["body"])

    # Невалидный токен отклоняется.
    r = client.post(
        "/auth/reset-password",
        json={"token": "definitely-not-a-token", "new_password": "resetpass1"},
    )
    assert r.status_code == 400

    # Сброс по токену из письма.
    r = client.post(
        "/auth/reset-password", json={"token": token, "new_password": "resetpass1"}
    )
    assert r.status_code == 204

    # Токен одноразовый.
    r = client.post(
        "/auth/reset-password", json={"token": token, "new_password": "resetpass2"}
    )
    assert r.status_code == 400

    # Вход только с новым паролем.
    r = client.post(
        "/auth/login", json={"email": user["email"], "password": "password123"}
    )
    assert r.status_code == 401
    r = client.post(
        "/auth/login", json={"email": user["email"], "password": "resetpass1"}
    )
    assert r.status_code == 200


def test_new_reset_request_invalidates_previous_token(client, make_user, mailbox):
    user = make_user("Два Токена")
    client.post("/auth/forgot-password", json={"email": user["email"]})
    client.post("/auth/forgot-password", json={"email": user["email"]})
    assert len(mailbox.sent) == 2
    old_token = _extract_token(mailbox.sent[0]["body"])
    new_token = _extract_token(mailbox.sent[1]["body"])

    r = client.post(
        "/auth/reset-password", json={"token": old_token, "new_password": "freshpass1"}
    )
    assert r.status_code == 400  # действует только последний
    r = client.post(
        "/auth/reset-password", json={"token": new_token, "new_password": "freshpass1"}
    )
    assert r.status_code == 204


def test_expired_reset_token_rejected(client, make_user, mailbox):
    from app.core.database import SessionLocal
    from app.models.password_reset import PasswordResetToken

    user = make_user("Просроченный Токен")
    client.post("/auth/forgot-password", json={"email": user["email"]})
    token = _extract_token(mailbox.sent[0]["body"])

    # Перематываем срок действия в прошлое напрямую в БД.
    db = SessionLocal()
    try:
        record = db.query(PasswordResetToken).order_by(
            PasswordResetToken.id.desc()
        ).first()
        record.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()
    finally:
        db.close()

    r = client.post(
        "/auth/reset-password", json={"token": token, "new_password": "latepass1"}
    )
    assert r.status_code == 400
