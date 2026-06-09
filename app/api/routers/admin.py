from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.deps import CurrentSuperadmin, DbSession
from app.core.pagination import Page, PageParams, page_params
from app.modules.superadmin import service as admin
from app.schemas.admin import (
    AdminAuditOut,
    AdminFamilyDetail,
    AdminFamilyOut,
    AdminStats,
    AdminUserDetail,
    AdminUserOut,
    ResetLinkOut,
)

# Все эндпоинты требуют суперадмина. Не-суперадмин получает 404 (см. deps).
router = APIRouter(prefix="/admin", tags=["admin"])

Pagination = Annotated[PageParams, Depends(page_params)]


# --------------------------------------------------------------------- stats ----
@router.get("/stats", response_model=AdminStats)
def stats(admin_user: CurrentSuperadmin, db: DbSession):
    return admin.get_stats(db)


# --------------------------------------------------------------------- users ----
@router.get("/users", response_model=Page[AdminUserOut])
def list_users(
    admin_user: CurrentSuperadmin,
    db: DbSession,
    page: Pagination,
    q: str | None = Query(None, max_length=120),
):
    items, total = admin.list_users(db, q=q, limit=page.limit, offset=page.offset)
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@router.get("/users/{user_id}", response_model=AdminUserDetail)
def get_user(user_id: int, admin_user: CurrentSuperadmin, db: DbSession):
    return admin.get_user_detail(db, user_id=user_id)


@router.post("/users/{user_id}/block", response_model=AdminUserOut)
def block_user(user_id: int, admin_user: CurrentSuperadmin, db: DbSession):
    return admin.set_user_blocked(
        db, actor=admin_user, user_id=user_id, blocked=True
    )


@router.post("/users/{user_id}/unblock", response_model=AdminUserOut)
def unblock_user(user_id: int, admin_user: CurrentSuperadmin, db: DbSession):
    return admin.set_user_blocked(
        db, actor=admin_user, user_id=user_id, blocked=False
    )


@router.post("/users/{user_id}/reset-password", response_model=ResetLinkOut)
def reset_user_password(user_id: int, admin_user: CurrentSuperadmin, db: DbSession):
    return admin.issue_password_reset(db, actor=admin_user, user_id=user_id)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int, admin_user: CurrentSuperadmin, db: DbSession):
    admin.delete_user(db, actor=admin_user, user_id=user_id)
    return None


# ------------------------------------------------------------------ families ----
@router.get("/families", response_model=Page[AdminFamilyOut])
def list_families(
    admin_user: CurrentSuperadmin,
    db: DbSession,
    page: Pagination,
    q: str | None = Query(None, max_length=120),
):
    items, total = admin.list_families(
        db, q=q, limit=page.limit, offset=page.offset
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@router.get("/families/{family_id}", response_model=AdminFamilyDetail)
def get_family(family_id: int, admin_user: CurrentSuperadmin, db: DbSession):
    return admin.get_family_detail(db, family_id=family_id)


@router.delete("/families/{family_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_family(family_id: int, admin_user: CurrentSuperadmin, db: DbSession):
    admin.delete_family(db, actor=admin_user, family_id=family_id)
    return None


# --------------------------------------------------------------------- audit ----
@router.get("/audit", response_model=Page[AdminAuditOut])
def list_audit(
    admin_user: CurrentSuperadmin,
    db: DbSession,
    page: Pagination,
    family_id: int | None = Query(None),
    action: str | None = Query(None, max_length=64),
):
    items, total = admin.list_audit(
        db,
        family_id=family_id,
        action=action,
        limit=page.limit,
        offset=page.offset,
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}
