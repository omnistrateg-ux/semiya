from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import SafetyStatus, SafetyType


class SosIn(BaseModel):
    dedup_key: str | None = Field(default=None, max_length=128)
    note: str | None = Field(default=None, max_length=500)
    # Координаты опциональны: SOS отправляется и без них.
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)


class StatusIn(BaseModel):
    type: SafetyType  # ожидается HOME или OK


class SafetyEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    family_id: int
    type: SafetyType
    status: SafetyStatus
    triggered_by: int
    dedup_key: str | None
    created_at: datetime
    cancel_deadline_at: datetime | None
    acked_by: int | None
    acked_at: datetime | None
    resolved_by: int | None
    resolved_at: datetime | None
    lat: float | None = None
    lon: float | None = None
    map_url: str | None = None
