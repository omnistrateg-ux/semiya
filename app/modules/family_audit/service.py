from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit import AuditLog


def record(
    db: Session,
    *,
    action: str,
    actor_user_id: int | None,
    family_id: int | None = None,
    target_type: str | None = None,
    target_id: int | None = None,
    meta: dict[str, Any] | None = None,
) -> AuditLog:
    """Записать запись аудита. Не коммитит — коммит делает вызывающий сервис."""
    log = AuditLog(
        action=action,
        actor_user_id=actor_user_id,
        family_id=family_id,
        target_type=target_type,
        target_id=target_id,
        meta=meta or {},
    )
    db.add(log)
    return log


def list_for_family(
    db: Session, family_id: int, *, limit: int, offset: int
) -> tuple[list[AuditLog], int]:
    base = select(AuditLog).where(AuditLog.family_id == family_id)
    total = len(db.execute(base).scalars().all())
    items = (
        db.execute(
            base.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return list(items), total
