from __future__ import annotations

import json
from typing import Protocol

from app.core.config import get_settings


class PushGone(Exception):
    """Подписка больше не действительна (404/410) — её следует удалить."""


class PushSender(Protocol):
    def send(self, *, subscription: dict, payload: dict) -> None:
        ...


class NullPushSender:
    """Заглушка: VAPID не настроен — push не отправляется."""

    def send(self, *, subscription: dict, payload: dict) -> None:
        return None


class WebPushSender:
    """Реальная отправка через pywebpush с VAPID-подписью."""

    def __init__(self, private_key: str, subject: str) -> None:
        self._private_key = private_key
        self._subject = subject

    def send(self, *, subscription: dict, payload: dict) -> None:
        from pywebpush import WebPushException, webpush

        try:
            webpush(
                subscription_info=subscription,
                data=json.dumps(payload, ensure_ascii=False),
                vapid_private_key=self._private_key,
                vapid_claims={"sub": self._subject},
                timeout=10,
            )
        except WebPushException as exc:
            status = getattr(exc.response, "status_code", None)
            if status in (404, 410):
                raise PushGone() from exc
            raise


_sender: PushSender | None = None


def get_push_sender() -> PushSender:
    global _sender
    if _sender is None:
        s = get_settings()
        if s.vapid_private_key and s.vapid_public_key:
            _sender = WebPushSender(s.vapid_private_key, s.vapid_subject)
        else:
            _sender = NullPushSender()
    return _sender


def set_push_sender(sender: PushSender | None) -> None:
    """Подмена реализации (используется в тестах)."""
    global _sender
    _sender = sender


def push_enabled() -> bool:
    s = get_settings()
    return bool(s.vapid_private_key and s.vapid_public_key)
