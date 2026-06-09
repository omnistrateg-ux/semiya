from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr

from app.models.enums import MemberStatus, Role


class AdminStats(BaseModel):
    users_total: int
    users_active: int
    users_blocked: int
    superadmins: int
    users_new_7d: int
    families_total: int
    families_new_7d: int
    members_active: int
    messages_total: int
    sos_active: int
    push_subscriptions: int
    push_enabled: bool
    smtp_configured: bool


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    display_name: str
    avatar_url: str | None = None
    is_superadmin: bool
    is_active: bool
    families_count: int
    created_at: datetime


class AdminMembershipOut(BaseModel):
    family_id: int
    family_name: str
    role: Role
    joined_at: datetime


class AdminUserDetail(AdminUserOut):
    memberships: list[AdminMembershipOut]


class AdminFamilyOut(BaseModel):
    id: int
    name: str
    members_count: int
    messages_count: int
    owners: list[str]
    created_at: datetime


class AdminFamilyMemberOut(BaseModel):
    user_id: int
    display_name: str | None = None
    email: EmailStr
    role: Role
    status: MemberStatus
    joined_at: datetime


class AdminFamilyDetail(AdminFamilyOut):
    members: list[AdminFamilyMemberOut]


class AdminAuditOut(BaseModel):
    id: int
    family_id: int | None = None
    actor_user_id: int | None = None
    actor_email: str | None = None
    action: str
    target_type: str | None = None
    target_id: int | None = None
    meta: dict[str, Any]
    created_at: datetime


class ResetLinkOut(BaseModel):
    reset_url: str
    expires_at: datetime
