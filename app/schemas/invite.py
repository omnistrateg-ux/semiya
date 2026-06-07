from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import InviteStatus, Role


class InviteCreate(BaseModel):
    role: Role
    ttl_hours: int = Field(default=72, ge=1, le=24 * 30)


class InviteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    family_id: int
    code: str
    role: Role
    status: InviteStatus
    expires_at: datetime
    created_at: datetime


class InvitePublicOut(BaseModel):
    """Публичная информация по коду — без раскрытия лишних деталей."""

    model_config = ConfigDict(from_attributes=True)

    code: str
    family_id: int
    role: Role
    status: InviteStatus
    expires_at: datetime
