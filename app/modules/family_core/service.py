from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict, not_found
from app.core.security import generate_invite_code
from app.core.timeutils import ensure_utc, utcnow
from app.models.enums import InviteStatus, MemberStatus, Role
from app.models.family import FamilyCell, FamilyInvite, FamilyMember
from app.modules.family_audit import service as audit
from app.modules.family_core.access import (
    count_active_owners,
    get_active_member,
    require_member,
    require_permission,
)
from app.modules.family_messaging.adapter import get_chat_adapter
from app.permissions import Permission

DEFAULT_INVITE_TTL_HOURS = 72


# ---------------------------------------------------------------- families ----
def create_family(db: Session, *, user_id: int, name: str) -> FamilyCell:
    clean = (name or "").strip()
    if not clean:
        raise bad_request("Family name must not be empty")
    family = FamilyCell(name=clean, created_by=user_id)
    db.add(family)
    db.flush()

    # Создатель становится OWNER.
    owner = FamilyMember(
        family_id=family.id,
        user_id=user_id,
        role=Role.OWNER,
        status=MemberStatus.ACTIVE,
    )
    db.add(owner)

    # Создаём основную беседу семьи.
    get_chat_adapter().ensure_main_conversation(db, family.id)

    audit.record(
        db,
        action="family.create",
        actor_user_id=user_id,
        family_id=family.id,
        target_type="family",
        target_id=family.id,
    )
    db.commit()
    db.refresh(family)
    return family


def list_families(db: Session, *, user_id: int) -> list[FamilyCell]:
    rows = db.execute(
        select(FamilyCell)
        .join(FamilyMember, FamilyMember.family_id == FamilyCell.id)
        .where(
            FamilyMember.user_id == user_id,
            FamilyMember.status == MemberStatus.ACTIVE,
        )
        .order_by(FamilyCell.created_at.desc())
    ).scalars().all()
    return list(rows)


def get_family(db: Session, *, family_id: int, user_id: int) -> FamilyCell:
    require_member(db, family_id, user_id)  # 404 для чужих/несуществующих
    family = db.get(FamilyCell, family_id)
    if family is None:
        raise not_found("Family not found")
    return family


# ----------------------------------------------------------------- invites ----
def create_invite(
    db: Session,
    *,
    family_id: int,
    user_id: int,
    role: Role,
    ttl_hours: int = DEFAULT_INVITE_TTL_HOURS,
) -> FamilyInvite:
    member = require_member(db, family_id, user_id)
    require_permission(member, Permission.INVITE_CREATE)
    # Invite не может назначать OWNER.
    if role == Role.OWNER:
        raise bad_request("Invite cannot grant OWNER role")

    invite = FamilyInvite(
        family_id=family_id,
        code=generate_invite_code(),
        role=role,
        status=InviteStatus.PENDING,
        single_use=True,
        created_by=user_id,
        expires_at=utcnow() + timedelta(hours=ttl_hours),
    )
    db.add(invite)
    audit.record(
        db,
        action="invite.create",
        actor_user_id=user_id,
        family_id=family_id,
        target_type="invite",
        meta={"role": role.value},
    )
    db.commit()
    db.refresh(invite)
    return invite


def get_invite_by_code(db: Session, *, code: str) -> FamilyInvite:
    invite = db.execute(
        select(FamilyInvite).where(FamilyInvite.code == code)
    ).scalar_one_or_none()
    if invite is None:
        raise not_found("Invite not found")
    return invite


def accept_invite(db: Session, *, code: str, user_id: int) -> FamilyMember:
    now = utcnow()
    invite = db.execute(
        select(FamilyInvite).where(FamilyInvite.code == code)
    ).scalar_one_or_none()
    if invite is None:
        raise not_found("Invite not found")

    # Просрочка: помечаем EXPIRED и блокируем.
    if invite.status == InviteStatus.PENDING and ensure_utc(invite.expires_at) <= now:
        db.execute(
            update(FamilyInvite)
            .where(
                FamilyInvite.code == code,
                FamilyInvite.status == InviteStatus.PENDING,
            )
            .values(status=InviteStatus.EXPIRED)
        )
        db.commit()
        raise bad_request("Invite expired")

    # Нельзя принять used/revoked/expired.
    if invite.status != InviteStatus.PENDING:
        raise bad_request(f"Invite is not acceptable (status={invite.status.value})")

    # Defense-in-depth: invite не назначает OWNER.
    if invite.role == Role.OWNER:
        raise bad_request("Invite cannot grant OWNER role")

    # Фиксируем нужные значения и освобождаем read-snapshot, чтобы атомарный
    # захват выполнялся в свежей транзакции (важно для SQLite WAL и конкуренции).
    family_id = invite.family_id
    invite_id = invite.id
    invite_role = invite.role
    db.rollback()

    # Атомарный захват single-use: только один UPDATE изменит PENDING-строку.
    try:
        result = db.execute(
            update(FamilyInvite)
            .where(
                FamilyInvite.code == code,
                FamilyInvite.status == InviteStatus.PENDING,
            )
            .values(
                status=InviteStatus.ACCEPTED,
                accepted_by=user_id,
                accepted_at=now,
            )
        )
    except OperationalError:
        # Конкурентная запись (database is locked / snapshot) — считаем, что
        # приглашение уже захвачено другим участником.
        db.rollback()
        raise conflict("Invite already used")
    if result.rowcount != 1:
        db.rollback()
        raise conflict("Invite already used")

    existing = get_active_member(db, family_id, user_id)
    member = existing
    if existing is None:
        member = FamilyMember(
            family_id=family_id,
            user_id=user_id,
            role=invite_role,
            status=MemberStatus.ACTIVE,
        )
        db.add(member)

    audit.record(
        db,
        action="invite.accept",
        actor_user_id=user_id,
        family_id=family_id,
        target_type="invite",
        target_id=invite_id,
    )
    try:
        db.commit()
    except IntegrityError:
        # Гонка по уникальному активному членству — считаем повторной попыткой.
        db.rollback()
        raise conflict("Invite already used")
    if member is not None:
        db.refresh(member)
    return member  # type: ignore[return-value]


def list_invites(
    db: Session, *, family_id: int, user_id: int
) -> list[FamilyInvite]:
    """Активные (PENDING) приглашения семьи. Только для тех, кто может приглашать."""
    member = require_member(db, family_id, user_id)
    require_permission(member, Permission.INVITE_CREATE)
    now = utcnow()
    rows = db.execute(
        select(FamilyInvite)
        .where(
            FamilyInvite.family_id == family_id,
            FamilyInvite.status == InviteStatus.PENDING,
            FamilyInvite.expires_at > now,
        )
        .order_by(FamilyInvite.created_at.desc())
    ).scalars().all()
    return list(rows)


def revoke_invite(
    db: Session, *, family_id: int, user_id: int, invite_id: int
) -> None:
    """Отозвать ещё не использованное приглашение."""
    member = require_member(db, family_id, user_id)
    require_permission(member, Permission.INVITE_CREATE)
    invite = db.get(FamilyInvite, invite_id)
    # Чужое/несуществующее приглашение -> 404 (приватность).
    if invite is None or invite.family_id != family_id:
        raise not_found("Invite not found")
    if invite.status != InviteStatus.PENDING:
        raise bad_request(
            f"Invite cannot be revoked (status={invite.status.value})"
        )
    invite.status = InviteStatus.REVOKED
    audit.record(
        db,
        action="invite.revoke",
        actor_user_id=user_id,
        family_id=family_id,
        target_type="invite",
        target_id=invite_id,
    )
    db.commit()


def leave_family(db: Session, *, family_id: int, user_id: int) -> None:
    """Добровольный выход из семьи. Последний OWNER выйти не может."""
    member = require_member(db, family_id, user_id)
    if member.role == Role.OWNER and count_active_owners(db, family_id) <= 1:
        raise bad_request(
            "The last OWNER cannot leave; transfer ownership first"
        )
    member.status = MemberStatus.REMOVED
    audit.record(
        db,
        action="member.leave",
        actor_user_id=user_id,
        family_id=family_id,
        target_type="member",
        target_id=member.id,
    )
    db.commit()


# ----------------------------------------------------------------- members ----
def list_members(db: Session, *, family_id: int, user_id: int) -> list[FamilyMember]:
    require_member(db, family_id, user_id)
    rows = db.execute(
        select(FamilyMember)
        .where(
            FamilyMember.family_id == family_id,
            FamilyMember.status == MemberStatus.ACTIVE,
        )
        .order_by(FamilyMember.joined_at.asc())
    ).scalars().all()
    return list(rows)


def _load_family_member(db: Session, family_id: int, member_id: int) -> FamilyMember:
    member = db.get(FamilyMember, member_id)
    if (
        member is None
        or member.family_id != family_id
        or member.status != MemberStatus.ACTIVE
    ):
        raise not_found("Member not found")
    return member


def update_member_role(
    db: Session,
    *,
    family_id: int,
    actor_user_id: int,
    member_id: int,
    new_role: Role,
) -> FamilyMember:
    actor = require_member(db, family_id, actor_user_id)
    require_permission(actor, Permission.ROLES_MANAGE)
    target = _load_family_member(db, family_id, member_id)

    # Нельзя понизить последнего OWNER (нужен transfer ownership заранее).
    if (
        target.role == Role.OWNER
        and new_role != Role.OWNER
        and count_active_owners(db, family_id) <= 1
    ):
        raise bad_request("Cannot demote the last OWNER; transfer ownership first")

    old_role = target.role
    target.role = new_role
    audit.record(
        db,
        action="member.role_update",
        actor_user_id=actor_user_id,
        family_id=family_id,
        target_type="member",
        target_id=member_id,
        meta={"from": old_role.value, "to": new_role.value},
    )
    db.commit()
    db.refresh(target)
    return target


def remove_member(
    db: Session,
    *,
    family_id: int,
    actor_user_id: int,
    member_id: int,
) -> None:
    actor = require_member(db, family_id, actor_user_id)
    require_permission(actor, Permission.MEMBERS_MANAGE)
    target = _load_family_member(db, family_id, member_id)

    # Нельзя удалить последнего OWNER.
    if target.role == Role.OWNER and count_active_owners(db, family_id) <= 1:
        raise bad_request("Cannot remove the last OWNER; transfer ownership first")

    target.status = MemberStatus.REMOVED
    audit.record(
        db,
        action="member.remove",
        actor_user_id=actor_user_id,
        family_id=family_id,
        target_type="member",
        target_id=member_id,
    )
    db.commit()
