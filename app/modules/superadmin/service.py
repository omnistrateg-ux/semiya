from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import bad_request, not_found
from app.core.timeutils import utcnow
from app.models.audit import AuditLog
from app.models.enums import MemberStatus, Role, SafetyStatus, SafetyType
from app.models.family import FamilyCell, FamilyMember
from app.models.messaging import Conversation, Message
from app.models.notification import Notification
from app.models.password_reset import PasswordResetToken
from app.models.push import PushSubscription
from app.models.safety import SafetyEvent
from app.models.user import User
from app.modules.family_audit import service as audit
from app.modules.family_auth import service as auth_service

RECENT_WINDOW_DAYS = 7


# ----------------------------------------------------------------- bootstrap ----
def bootstrap_superadmin(db: Session, user: User) -> User:
    """Если email пользователя есть в FAMILY_CELL_SUPERADMIN_EMAILS — выдать флаг.

    Идемпотентно: повышает только тех, у кого флага ещё нет. Вызывается при входе.
    """
    if user.is_superadmin:
        return user
    if user.email.lower() not in get_settings().superadmin_email_set:
        return user
    user.is_superadmin = True
    audit.record(
        db,
        action="superadmin.bootstrap",
        actor_user_id=user.id,
        target_type="user",
        target_id=user.id,
        meta={"email": user.email},
    )
    db.commit()
    db.refresh(user)
    return user


# --------------------------------------------------------------------- stats ----
def get_stats(db: Session) -> dict[str, Any]:
    settings = get_settings()
    since = utcnow() - timedelta(days=RECENT_WINDOW_DAYS)

    def scalar(stmt) -> int:
        return int(db.execute(stmt).scalar_one())

    users_total = scalar(select(func.count(User.id)))
    users_active = scalar(select(func.count(User.id)).where(User.is_active.is_(True)))
    superadmins = scalar(
        select(func.count(User.id)).where(User.is_superadmin.is_(True))
    )
    users_new_7d = scalar(
        select(func.count(User.id)).where(User.created_at >= since)
    )
    families_total = scalar(select(func.count(FamilyCell.id)))
    families_new_7d = scalar(
        select(func.count(FamilyCell.id)).where(FamilyCell.created_at >= since)
    )
    members_active = scalar(
        select(func.count(FamilyMember.id)).where(
            FamilyMember.status == MemberStatus.ACTIVE
        )
    )
    messages_total = scalar(select(func.count(Message.id)))
    sos_active = scalar(
        select(func.count(SafetyEvent.id)).where(
            SafetyEvent.type == SafetyType.SOS,
            SafetyEvent.status.in_([SafetyStatus.ACTIVE, SafetyStatus.ACKED]),
        )
    )
    push_subscriptions = scalar(select(func.count(PushSubscription.id)))

    return {
        "users_total": users_total,
        "users_active": users_active,
        "users_blocked": users_total - users_active,
        "superadmins": superadmins,
        "users_new_7d": users_new_7d,
        "families_total": families_total,
        "families_new_7d": families_new_7d,
        "members_active": members_active,
        "messages_total": messages_total,
        "sos_active": sos_active,
        "push_subscriptions": push_subscriptions,
        "push_enabled": bool(
            settings.vapid_public_key and settings.vapid_private_key
        ),
        "smtp_configured": settings.smtp_host is not None,
    }


# --------------------------------------------------------------------- users ----
def _active_membership_counts(db: Session, user_ids: list[int]) -> dict[int, int]:
    """Число активных членств для набора пользователей (одним запросом)."""
    if not user_ids:
        return {}
    rows = db.execute(
        select(FamilyMember.user_id, func.count(FamilyMember.id))
        .where(
            FamilyMember.user_id.in_(user_ids),
            FamilyMember.status == MemberStatus.ACTIVE,
        )
        .group_by(FamilyMember.user_id)
    ).all()
    return {uid: cnt for uid, cnt in rows}


def list_users(
    db: Session, *, q: str | None, limit: int, offset: int
) -> tuple[list[dict[str, Any]], int]:
    base = select(User)
    if q and q.strip():
        # func.lower с обеих сторон: ASCII-регистронезависимо везде, а в Postgres
        # ещё и для кириллицы (в SQLite lower() не сворачивает не-ASCII — поиск по
        # кириллице остаётся регистрозависимым, но согласованным).
        pattern = func.lower(f"%{q.strip()}%")
        base = base.where(
            or_(
                func.lower(User.email).like(pattern),
                func.lower(User.display_name).like(pattern),
            )
        )
    total = int(
        db.execute(select(func.count()).select_from(base.subquery())).scalar_one()
    )
    users = list(
        db.execute(
            base.order_by(User.created_at.desc(), User.id.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    counts = _active_membership_counts(db, [u.id for u in users])
    return [_user_summary(u, counts.get(u.id, 0)) for u in users], total


def _user_summary(user: User, families_count: int) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "avatar_url": user.avatar_url,
        "is_superadmin": user.is_superadmin,
        "is_active": user.is_active,
        "families_count": families_count,
        "created_at": user.created_at,
    }


def _require_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise not_found("User not found")
    return user


def get_user_detail(db: Session, *, user_id: int) -> dict[str, Any]:
    user = _require_user(db, user_id)
    rows = db.execute(
        select(FamilyMember, FamilyCell.name)
        .join(FamilyCell, FamilyCell.id == FamilyMember.family_id)
        .where(
            FamilyMember.user_id == user_id,
            FamilyMember.status == MemberStatus.ACTIVE,
        )
        .order_by(FamilyMember.joined_at.asc())
    ).all()
    memberships = [
        {
            "family_id": m.family_id,
            "family_name": name,
            "role": m.role,
            "joined_at": m.joined_at,
        }
        for m, name in rows
    ]
    summary = _user_summary(user, len(memberships))
    summary["memberships"] = memberships
    return summary


def set_user_blocked(
    db: Session, *, actor: User, user_id: int, blocked: bool
) -> dict[str, Any]:
    target = _require_user(db, user_id)
    if target.id == actor.id:
        raise bad_request("You cannot block your own account")
    if blocked and target.is_superadmin:
        raise bad_request("Cannot block a superadmin")
    target.is_active = not blocked
    audit.record(
        db,
        action="superadmin.user_block" if blocked else "superadmin.user_unblock",
        actor_user_id=actor.id,
        target_type="user",
        target_id=target.id,
        meta={"email": target.email},
    )
    db.commit()
    db.refresh(target)
    counts = _active_membership_counts(db, [target.id])
    return _user_summary(target, counts.get(target.id, 0))


def issue_password_reset(
    db: Session, *, actor: User, user_id: int
) -> dict[str, Any]:
    """Сгенерировать ссылку сброса пароля и вернуть её администратору."""
    target = _require_user(db, user_id)
    token, expires_at = auth_service.issue_reset_token(db, user=target)
    audit.record(
        db,
        action="superadmin.user_reset_password",
        actor_user_id=actor.id,
        target_type="user",
        target_id=target.id,
        meta={"email": target.email},
    )
    db.commit()
    return {
        "reset_url": auth_service.reset_link_for(token),
        "expires_at": expires_at,
    }


def _sole_owner_family_ids(db: Session, user_id: int) -> list[int]:
    """Семьи, где пользователь — единственный активный OWNER."""
    owned = db.execute(
        select(FamilyMember.family_id).where(
            FamilyMember.user_id == user_id,
            FamilyMember.role == Role.OWNER,
            FamilyMember.status == MemberStatus.ACTIVE,
        )
    ).scalars().all()
    sole: list[int] = []
    for fid in owned:
        owners = int(
            db.execute(
                select(func.count(FamilyMember.id)).where(
                    FamilyMember.family_id == fid,
                    FamilyMember.role == Role.OWNER,
                    FamilyMember.status == MemberStatus.ACTIVE,
                )
            ).scalar_one()
        )
        if owners <= 1:
            sole.append(fid)
    return sole


def delete_user(db: Session, *, actor: User, user_id: int) -> None:
    """Полностью удалить пользователя, аккуратно расчистив все ссылки.

    Семьи, где пользователь был единственным OWNER, сначала надо удалить
    или передать владение — иначе они осиротеют (защитное правило).
    """
    target = _require_user(db, user_id)
    if target.id == actor.id:
        raise bad_request("You cannot delete your own account")
    if target.is_superadmin:
        raise bad_request("Cannot delete a superadmin")

    sole = _sole_owner_family_ids(db, user_id)
    if sole:
        raise bad_request(
            "User is the only OWNER of families "
            f"{sole}; delete or reassign them first"
        )

    email = target.email

    # Аудит фиксируем заранее (actor — суперадмин, не удаляется).
    audit.record(
        db,
        action="superadmin.user_delete",
        actor_user_id=actor.id,
        target_type="user",
        target_id=user_id,
        meta={"email": email},
    )

    # Личные данные пользователя удаляем.
    db.execute(delete(PushSubscription).where(PushSubscription.user_id == user_id))
    db.execute(
        delete(PasswordResetToken).where(PasswordResetToken.user_id == user_id)
    )
    db.execute(delete(FamilyMember).where(FamilyMember.user_id == user_id))
    db.execute(delete(Notification).where(Notification.user_id == user_id))

    # Приглашения: принятые этим пользователем обезличиваем, созданные —
    # переписываем на админа (created_by не может быть NULL).
    from app.models.family import FamilyInvite

    db.execute(
        update(FamilyInvite)
        .where(FamilyInvite.accepted_by == user_id)
        .values(accepted_by=None)
    )
    db.execute(
        update(FamilyInvite)
        .where(FamilyInvite.created_by == user_id)
        .values(created_by=actor.id)
    )

    # События SOS, инициированные пользователем: открепляем уведомления других
    # людей, затем удаляем сами события.
    event_ids = db.execute(
        select(SafetyEvent.id).where(SafetyEvent.triggered_by == user_id)
    ).scalars().all()
    if event_ids:
        db.execute(
            update(Notification)
            .where(Notification.related_event_id.in_(event_ids))
            .values(related_event_id=None)
        )
        db.execute(delete(SafetyEvent).where(SafetyEvent.id.in_(event_ids)))
    # Участие пользователя в чужих событиях (ack/resolve) обезличиваем.
    db.execute(
        update(SafetyEvent)
        .where(SafetyEvent.acked_by == user_id)
        .values(acked_by=None)
    )
    db.execute(
        update(SafetyEvent)
        .where(SafetyEvent.resolved_by == user_id)
        .values(resolved_by=None)
    )

    # Сообщения и аудит обезличиваем (история сохраняется).
    db.execute(
        update(Message).where(Message.sender_id == user_id).values(sender_id=None)
    )
    db.execute(
        update(AuditLog)
        .where(AuditLog.actor_user_id == user_id)
        .values(actor_user_id=None)
    )
    # Семьи, созданные пользователем, остаются — авторство переписываем на админа.
    db.execute(
        update(FamilyCell)
        .where(FamilyCell.created_by == user_id)
        .values(created_by=actor.id)
    )

    db.delete(target)
    db.commit()


# ------------------------------------------------------------------ families ----
def list_families(
    db: Session, *, q: str | None, limit: int, offset: int
) -> tuple[list[dict[str, Any]], int]:
    base = select(FamilyCell)
    if q and q.strip():
        pattern = func.lower(f"%{q.strip()}%")
        base = base.where(func.lower(FamilyCell.name).like(pattern))
    total = int(
        db.execute(select(func.count()).select_from(base.subquery())).scalar_one()
    )
    families = list(
        db.execute(
            base.order_by(FamilyCell.created_at.desc(), FamilyCell.id.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    fids = [f.id for f in families]
    member_counts = _family_member_counts(db, fids)
    message_counts = _family_message_counts(db, fids)
    owners = _family_owner_names(db, fids)
    return [
        {
            "id": f.id,
            "name": f.name,
            "members_count": member_counts.get(f.id, 0),
            "messages_count": message_counts.get(f.id, 0),
            "owners": owners.get(f.id, []),
            "created_at": f.created_at,
        }
        for f in families
    ], total


def _family_member_counts(db: Session, fids: list[int]) -> dict[int, int]:
    if not fids:
        return {}
    rows = db.execute(
        select(FamilyMember.family_id, func.count(FamilyMember.id))
        .where(
            FamilyMember.family_id.in_(fids),
            FamilyMember.status == MemberStatus.ACTIVE,
        )
        .group_by(FamilyMember.family_id)
    ).all()
    return {fid: cnt for fid, cnt in rows}


def _family_message_counts(db: Session, fids: list[int]) -> dict[int, int]:
    if not fids:
        return {}
    rows = db.execute(
        select(Message.family_id, func.count(Message.id))
        .where(Message.family_id.in_(fids))
        .group_by(Message.family_id)
    ).all()
    return {fid: cnt for fid, cnt in rows}


def _family_owner_names(db: Session, fids: list[int]) -> dict[int, list[str]]:
    if not fids:
        return {}
    rows = db.execute(
        select(FamilyMember.family_id, User.display_name)
        .join(User, User.id == FamilyMember.user_id)
        .where(
            FamilyMember.family_id.in_(fids),
            FamilyMember.role == Role.OWNER,
            FamilyMember.status == MemberStatus.ACTIVE,
        )
    ).all()
    out: dict[int, list[str]] = {}
    for fid, name in rows:
        out.setdefault(fid, []).append(name)
    return out


def _require_family(db: Session, family_id: int) -> FamilyCell:
    family = db.get(FamilyCell, family_id)
    if family is None:
        raise not_found("Family not found")
    return family


def get_family_detail(db: Session, *, family_id: int) -> dict[str, Any]:
    family = _require_family(db, family_id)
    rows = db.execute(
        select(FamilyMember, User)
        .join(User, User.id == FamilyMember.user_id)
        .where(
            FamilyMember.family_id == family_id,
            FamilyMember.status == MemberStatus.ACTIVE,
        )
        .order_by(FamilyMember.joined_at.asc())
    ).all()
    members = [
        {
            "user_id": u.id,
            "display_name": u.display_name,
            "email": u.email,
            "role": m.role,
            "status": m.status,
            "joined_at": m.joined_at,
        }
        for m, u in rows
    ]
    counts = _family_member_counts(db, [family_id])
    msg_counts = _family_message_counts(db, [family_id])
    owners = _family_owner_names(db, [family_id])
    return {
        "id": family.id,
        "name": family.name,
        "members_count": counts.get(family_id, 0),
        "messages_count": msg_counts.get(family_id, 0),
        "owners": owners.get(family_id, []),
        "created_at": family.created_at,
        "members": members,
    }


def delete_family(db: Session, *, actor: User, family_id: int) -> None:
    """Удалить семью и все связанные данные (чат, события, приглашения, аудит)."""
    family = _require_family(db, family_id)
    name = family.name
    member_count = _family_member_counts(db, [family_id]).get(family_id, 0)

    # Порядок важен: сообщения раньше бесед (составной FK),
    # уведомления раньше событий (related_event_id FK).
    db.execute(delete(Message).where(Message.family_id == family_id))
    db.execute(delete(Conversation).where(Conversation.family_id == family_id))
    db.execute(delete(Notification).where(Notification.family_id == family_id))
    db.execute(delete(SafetyEvent).where(SafetyEvent.family_id == family_id))
    from app.models.family import FamilyInvite, FamilyMember as _FM

    db.execute(delete(FamilyInvite).where(FamilyInvite.family_id == family_id))
    db.execute(delete(_FM).where(_FM.family_id == family_id))
    db.execute(delete(AuditLog).where(AuditLog.family_id == family_id))

    # Платформенная запись аудита переживает удаление (family_id=None).
    audit.record(
        db,
        action="superadmin.family_delete",
        actor_user_id=actor.id,
        family_id=None,
        target_type="family",
        target_id=family_id,
        meta={"name": name, "members": member_count},
    )
    db.delete(family)
    db.commit()


# --------------------------------------------------------------------- audit ----
def list_audit(
    db: Session,
    *,
    family_id: int | None,
    action: str | None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    base = select(AuditLog)
    if family_id is not None:
        base = base.where(AuditLog.family_id == family_id)
    if action:
        base = base.where(AuditLog.action == action)
    total = int(
        db.execute(select(func.count()).select_from(base.subquery())).scalar_one()
    )
    logs = list(
        db.execute(
            base.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    # Email акторов одним запросом (для читаемости в UI).
    actor_ids = [log.actor_user_id for log in logs if log.actor_user_id is not None]
    emails: dict[int, str] = {}
    if actor_ids:
        rows = db.execute(
            select(User.id, User.email).where(User.id.in_(actor_ids))
        ).all()
        emails = {uid: email for uid, email in rows}
    return [
        {
            "id": log.id,
            "family_id": log.family_id,
            "actor_user_id": log.actor_user_id,
            "actor_email": emails.get(log.actor_user_id)
            if log.actor_user_id is not None
            else None,
            "action": log.action,
            "target_type": log.target_type,
            "target_id": log.target_id,
            "meta": log.meta,
            "created_at": log.created_at,
        }
        for log in logs
    ], total
