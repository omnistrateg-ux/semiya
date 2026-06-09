from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import MemberStatus, Role


class MemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    family_id: int
    user_id: int
    display_name: str | None = None
    avatar_url: str | None = None
    role: Role
    status: MemberStatus
    joined_at: datetime


class MemberRoleUpdate(BaseModel):
    role: Role
