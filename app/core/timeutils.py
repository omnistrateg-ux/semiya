from __future__ import annotations

from datetime import datetime, timezone


def utcnow() -> datetime:
    """Текущее время в UTC (timezone-aware). Единственный источник времени в проекте."""
    return datetime.now(timezone.utc)


def ensure_utc(value: datetime) -> datetime:
    """Приводит naive datetime к UTC, не меняя aware-значения."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
