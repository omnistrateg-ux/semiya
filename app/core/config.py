from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Конфигурация приложения. Значения берутся из env с префиксом FAMILY_CELL_."""

    model_config = SettingsConfigDict(
        env_prefix="FAMILY_CELL_",
        env_file=".env",
        extra="ignore",
    )

    database_url: str = "sqlite:///./family_cell.db"
    jwt_secret: str = "change-me-in-production"
    jwt_expire_minutes: int = 10080  # 7 дней
    # Окно, в течение которого инициатор SOS (CHILD/ELDER) может отменить событие.
    sos_cancel_window_seconds: int = 120

    # Каталог для загружаемых файлов (аватары). Создаётся при старте.
    media_dir: str = "./media"
    # Максимальный размер аватара в байтах (2 МБ).
    avatar_max_bytes: int = 2 * 1024 * 1024
    # Базовый URL приложения — используется в ссылках сброса пароля.
    base_url: str = "http://127.0.0.1:8000"
    # Web Push (VAPID). Если ключи не заданы — push тихо отключён.
    vapid_public_key: str | None = None   # applicationServerKey (base64url)
    vapid_private_key: str | None = None  # приватный ключ в формате PEM
    vapid_subject: str = "mailto:admin@family-cell.local"
    # Время жизни ссылки сброса пароля.
    reset_token_ttl_minutes: int = 60
    # SMTP. Если host не задан — письма выводятся в лог (dev-режим).
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "no-reply@family-cell.local"
    smtp_starttls: bool = True
    # Платформенные суперадмины: email через запятую. При входе такие
    # пользователи автоматически получают флаг is_superadmin (bootstrap).
    superadmin_emails: str = ""

    @property
    def superadmin_email_set(self) -> set[str]:
        """Нормализованное (lowercase) множество email суперадминов из env."""
        return {
            e.strip().lower()
            for e in self.superadmin_emails.split(",")
            if e.strip()
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
