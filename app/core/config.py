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


@lru_cache
def get_settings() -> Settings:
    return Settings()
