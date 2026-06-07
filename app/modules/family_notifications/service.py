from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import not_found
from app.core.timeutils import utcnow
from app.models.notification import Notification


def list_notifications(
    db: Session, *, user_id: int, limit: int, offset: int
) -> tuple[list[Notification], int]:
    base = select(Notification).where(Notification.user_id == user_id)
    total = len(db.execute(base).scalars().all())
    items = (
        db.execute(
            base.order_by(Notification.created_at.desc(), Notification.id.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return list(items), total


def mark_read(db: Session, *, notification_id: int, user_id: int) -> Notification:
    notif = db.get(Notification, notification_id)
    # IDOR-защита: чужое (или несуществующее) уведомление -> 404 (приватность).
    if notif is None or notif.user_id != user_id:
        raise not_found("Notification not found")
    if notif.read_at is None:
        notif.read_at = utcnow()
        db.commit()
        db.refresh(notif)
    return notif
