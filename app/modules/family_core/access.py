from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import forbidden, not_found
from app.models.enums import MemberStatus, Role
from app.models.family import FamilyMember
from app.permissions import Permission, has_permission


def get_active_member(
    db: Session, family_id: int, user_id: int
) -> FamilyMember | None:
    return db.execute(
        select(FamilyMember).where(
            FamilyMember.family_id == family_id,
            FamilyMember.user_id == user_id,
            FamilyMember.status == MemberStatus.ACTIVE,
        )
    ).scalar_one_or_none()


def require_member(db: Session, family_id: int, user_id: int) -> FamilyMember:
    """Активное членство обязательно. Для чужих/несуществующих семей -> 404 (приватность)."""
    member = get_active_member(db, family_id, user_id)
    if member is None:
        raise not_found("Family not found")
    return member


def require_permission(member: FamilyMember, permission: Permission) -> None:
    """Член семьи без права -> 403 (он знает о существовании семьи)."""
    if not has_permission(member.role, permission):
        raise forbidden(f"Permission denied: {permission.value}")


def count_active_owners(db: Session, family_id: int) -> int:
    rows = db.execute(
        select(FamilyMember.id).where(
            FamilyMember.family_id == family_id,
            FamilyMember.role == Role.OWNER,
            FamilyMember.status == MemberStatus.ACTIVE,
        )
    ).all()
    return len(rows)
