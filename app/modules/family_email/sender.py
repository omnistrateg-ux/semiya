from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Protocol

from app.core.config import Settings, get_settings


class EmailSender(Protocol):
    """Интерфейс отправки писем. Реализация выбирается настройками."""

    def send(self, *, to: str, subject: str, body: str) -> None:
        ...


class ConsoleEmailSender:
    """Dev-режим: письмо выводится в лог сервера (SMTP не настроен)."""

    def send(self, *, to: str, subject: str, body: str) -> None:
        print(
            f"\n=== EMAIL (dev) ===\nTo: {to}\nSubject: {subject}\n\n{body}\n===================\n",
            flush=True,
        )


class SmtpEmailSender:
    """Отправка через SMTP стандартной библиотекой (без внешних зависимостей)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def send(self, *, to: str, subject: str, body: str) -> None:
        s = self._settings
        msg = EmailMessage()
        msg["From"] = s.smtp_from
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        with smtplib.SMTP(s.smtp_host, s.smtp_port) as smtp:
            if s.smtp_starttls:
                smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password or "")
            smtp.send_message(msg)


_sender: EmailSender | None = None


def get_email_sender() -> EmailSender:
    global _sender
    if _sender is None:
        settings = get_settings()
        _sender = (
            SmtpEmailSender(settings) if settings.smtp_host else ConsoleEmailSender()
        )
    return _sender


def set_email_sender(sender: EmailSender | None) -> None:
    """Подмена реализации (используется в тестах)."""
    global _sender
    _sender = sender
