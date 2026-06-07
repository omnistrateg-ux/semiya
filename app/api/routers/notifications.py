from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.deps import CurrentUser, DbSession
from app.core.pagination import Page, PageParams, page_params
from app.modules.family_notifications import service as notifications
from app.schemas.notification import NotificationOut

router = APIRouter(tags=["notifications"])

Pagination = Annotated[PageParams, Depends(page_params)]


@router.get("/notifications", response_model=Page[NotificationOut])
def list_notifications(user: CurrentUser, db: DbSession, page: Pagination):
    items, total = notifications.list_notifications(
        db, user_id=user.id, limit=page.limit, offset=page.offset
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: int, user: CurrentUser, db: DbSession):
    return notifications.mark_read(
        db, notification_id=notification_id, user_id=user.id
    )
