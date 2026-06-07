from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import NotificationType


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    family_id: int
    type: NotificationType
    title: str
    body: str
    related_event_id: int | None
    read_at: datetime | None
    created_at: datetime
