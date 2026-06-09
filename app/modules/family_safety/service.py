from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import bad_request, forbidden, not_found
from app.core.timeutils import ensure_utc, utcnow
from app.models.enums import (
    MemberStatus,
    NotificationType,
    Role,
    SafetyStatus,
    SafetyType,
)
from app.models.family import FamilyMember
from app.models.safety import SafetyEvent
from app.modules.family_audit import service as audit
from app.modules.family_core.access import require_member, require_permission
from app.modules.family_messaging import service as messaging
from app.modules.family_notifications import dispatcher
from app.modules.family_push import service as push
from app.permissions import Permission
from app.realtime.gateway import get_realtime_gateway


def _owner_adult_user_ids(
    db: Session, family_id: int, *, exclude_user_id: int | None
) -> list[int]:
    rows = db.execute(
        select(FamilyMember.user_id).where(
            FamilyMember.family_id == family_id,
            FamilyMember.status == MemberStatus.ACTIVE,
            FamilyMember.role.in_([Role.OWNER, Role.ADULT]),
        )
    ).scalars().all()
    return [uid for uid in rows if uid != exclude_user_id]


def create_sos(
    db: Session,
    *,
    family_id: int,
    user_id: int,
    dedup_key: str | None = None,
    note: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
) -> SafetyEvent:
    member = require_member(db, family_id, user_id)
    require_permission(member, Permission.SOS_CREATE)

    # Идемпотентность: если активный SOS с тем же dedup_key уже есть — вернуть его.
    if dedup_key:
        existing = db.execute(
            select(SafetyEvent).where(
                SafetyEvent.family_id == family_id,
                SafetyEvent.dedup_key == dedup_key,
                SafetyEvent.status == SafetyStatus.ACTIVE,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing

    settings = get_settings()
    now = utcnow()
    # Координаты учитываются только если переданы обе.
    has_coords = lat is not None and lon is not None
    event = SafetyEvent(
        family_id=family_id,
        type=SafetyType.SOS,
        status=SafetyStatus.ACTIVE,
        triggered_by=user_id,
        dedup_key=dedup_key,
        lat=lat if has_coords else None,
        lon=lon if has_coords else None,
        created_at=now,
        cancel_deadline_at=now
        + timedelta(seconds=settings.sos_cancel_window_seconds),
    )
    db.add(event)
    try:
        db.flush()
    except IntegrityError:
        # Гонка по уникальному активному dedup_key — возвращаем существующее событие.
        db.rollback()
        existing = db.execute(
            select(SafetyEvent).where(
                SafetyEvent.family_id == family_id,
                SafetyEvent.dedup_key == dedup_key,
                SafetyEvent.status == SafetyStatus.ACTIVE,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing
        raise

    # Системное сообщение в основную беседу.
    body = "SOS: запрошена помощь" + (f" — {note.strip()}" if note else "")
    if event.map_url:
        body += f"\n📍 Местоположение: {event.map_url}"
    messaging.post_system_message(db, family_id=family_id, body=body)

    # In-app уведомления OWNER/ADULT, исключая инициатора.
    recipients = _owner_adult_user_ids(db, family_id, exclude_user_id=user_id)
    dispatcher.dispatch(
        db,
        user_ids=recipients,
        family_id=family_id,
        type=NotificationType.SOS,
        title="SOS в семье",
        body=body,
        related_event_id=event.id,
    )

    audit.record(
        db,
        action="safety.sos",
        actor_user_id=user_id,
        family_id=family_id,
        target_type="safety_event",
        target_id=event.id,
        meta={"dedup_key": dedup_key},
    )
    db.commit()
    db.refresh(event)
    get_realtime_gateway().publish(family_id, "safety.sos", {"event_id": event.id})
    push.push_to_users(
        db, user_ids=recipients, title="🆘 SOS в семье", body=body, url="/#view=safety"
    )
    return event


def set_status(
    db: Session,
    *,
    family_id: int,
    user_id: int,
    status_type: SafetyType,
) -> SafetyEvent:
    member = require_member(db, family_id, user_id)
    require_permission(member, Permission.STATUS_SET)
    if status_type not in (SafetyType.HOME, SafetyType.OK):
        raise bad_request("status must be HOME or OK")

    now = utcnow()
    event = SafetyEvent(
        family_id=family_id,
        type=status_type,
        status=SafetyStatus.RESOLVED,  # статус-событие информационное, не требует action
        triggered_by=user_id,
        created_at=now,
        resolved_by=user_id,
        resolved_at=now,
    )
    db.add(event)
    db.flush()

    label = "дома" if status_type == SafetyType.HOME else "всё в порядке"
    messaging.post_system_message(
        db, family_id=family_id, body=f"Статус: {label}"
    )
    audit.record(
        db,
        action="safety.status",
        actor_user_id=user_id,
        family_id=family_id,
        target_type="safety_event",
        target_id=event.id,
        meta={"type": status_type.value},
    )
    db.commit()
    db.refresh(event)
    return event


def list_events(
    db: Session, *, family_id: int, user_id: int, limit: int, offset: int
) -> tuple[list[SafetyEvent], int]:
    member = require_member(db, family_id, user_id)
    require_permission(member, Permission.SOS_VIEW)
    base = select(SafetyEvent).where(SafetyEvent.family_id == family_id)
    total = len(db.execute(base).scalars().all())
    items = (
        db.execute(
            base.order_by(SafetyEvent.created_at.desc(), SafetyEvent.id.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return list(items), total


def _load_event_for_user(db: Session, event_id: int, user_id: int) -> SafetyEvent:
    """Загрузить событие c проверкой членства. Чужое/несуществующее -> 404 (IDOR)."""
    event = db.get(SafetyEvent, event_id)
    if event is None:
        raise not_found("Safety event not found")
    # Членство в семье события обязательно, иначе 404 (не раскрываем существование).
    require_member(db, event.family_id, user_id)
    return event


def ack_event(db: Session, *, event_id: int, user_id: int) -> SafetyEvent:
    event = _load_event_for_user(db, event_id, user_id)
    member = require_member(db, event.family_id, user_id)
    require_permission(member, Permission.SOS_ACK)
    if event.type != SafetyType.SOS:
        raise bad_request("Only SOS events can be acknowledged")
    if event.status != SafetyStatus.ACTIVE:
        raise bad_request(f"Event is not active (status={event.status.value})")

    now = utcnow()
    event.status = SafetyStatus.ACKED
    event.acked_by = user_id
    event.acked_at = now
    dispatcher.dispatch(
        db,
        user_ids=[event.triggered_by],
        family_id=event.family_id,
        type=NotificationType.SOS_ACKED,
        title="SOS принят",
        body="Ваш SOS принят в работу",
        related_event_id=event.id,
    )
    audit.record(
        db,
        action="safety.ack",
        actor_user_id=user_id,
        family_id=event.family_id,
        target_type="safety_event",
        target_id=event.id,
    )
    db.commit()
    db.refresh(event)
    push.push_to_users(
        db,
        user_ids=[event.triggered_by],
        title="SOS принят",
        body="Ваш SOS принят в работу",
        url="/#view=safety",
    )
    return event


def resolve_event(db: Session, *, event_id: int, user_id: int) -> SafetyEvent:
    event = _load_event_for_user(db, event_id, user_id)
    member = require_member(db, event.family_id, user_id)
    require_permission(member, Permission.SOS_RESOLVE)
    if event.type != SafetyType.SOS:
        raise bad_request("Only SOS events can be resolved")
    if event.status in (SafetyStatus.RESOLVED, SafetyStatus.CANCELLED):
        raise bad_request(f"Event already closed (status={event.status.value})")

    now = utcnow()
    event.status = SafetyStatus.RESOLVED
    event.resolved_by = user_id
    event.resolved_at = now
    dispatcher.dispatch(
        db,
        user_ids=[event.triggered_by],
        family_id=event.family_id,
        type=NotificationType.SOS_RESOLVED,
        title="SOS закрыт",
        body="Ваш SOS отмечен как разрешённый",
        related_event_id=event.id,
    )
    audit.record(
        db,
        action="safety.resolve",
        actor_user_id=user_id,
        family_id=event.family_id,
        target_type="safety_event",
        target_id=event.id,
    )
    db.commit()
    db.refresh(event)
    push.push_to_users(
        db,
        user_ids=[event.triggered_by],
        title="SOS закрыт",
        body="Ваш SOS отмечен как разрешённый",
        url="/#view=safety",
    )
    return event


def cancel_own_event(db: Session, *, event_id: int, user_id: int) -> SafetyEvent:
    event = _load_event_for_user(db, event_id, user_id)
    member = require_member(db, event.family_id, user_id)
    require_permission(member, Permission.SOS_CANCEL_OWN)
    if event.triggered_by != user_id:
        # Чужое событие отменять нельзя — 404 ради приватности.
        raise not_found("Safety event not found")
    if event.type != SafetyType.SOS:
        raise bad_request("Only SOS events can be cancelled")
    if event.status != SafetyStatus.ACTIVE:
        raise bad_request(f"Event is not active (status={event.status.value})")
    if (
        event.cancel_deadline_at is not None
        and utcnow() > ensure_utc(event.cancel_deadline_at)
    ):
        raise forbidden("Cancel window has expired")

    event.status = SafetyStatus.CANCELLED
    audit.record(
        db,
        action="safety.cancel",
        actor_user_id=user_id,
        family_id=event.family_id,
        target_type="safety_event",
        target_id=event.id,
    )
    db.commit()
    db.refresh(event)
    return event
