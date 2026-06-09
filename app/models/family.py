from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    text,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.timeutils import utcnow
from app.models.enums import InviteStatus, MemberStatus, Role

if TYPE_CHECKING:
    from app.models.user import User


class FamilyCell(Base):
    __tablename__ = "families"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class FamilyMember(Base):
    __tablename__ = "family_members"
    __table_args__ = (
        # Unique active member (user, family): пользователь может иметь только
        # одно активное членство в конкретной семье. Частичный уникальный индекс.
        Index(
            "uq_active_member",
            "user_id",
            "family_id",
            unique=True,
            sqlite_where=text("status = 'ACTIVE'"),
            postgresql_where=text("status = 'ACTIVE'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(
        ForeignKey("families.id"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[Role] = mapped_column(SAEnum(Role, name="role"))
    status: Mapped[MemberStatus] = mapped_column(
        SAEnum(MemberStatus, name="member_status"),
        default=MemberStatus.ACTIVE,
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )

    user: Mapped[User] = relationship(
        "User", lazy="joined", foreign_keys=[user_id], viewonly=True
    )

    @property
    def display_name(self) -> str | None:
        """Имя пользователя для API/UI (MemberOut.display_name)."""
        return self.user.display_name if self.user is not None else None

    @property
    def avatar_url(self) -> str | None:
        """URL аватара пользователя для API/UI (MemberOut.avatar_url)."""
        return self.user.avatar_url if self.user is not None else None


class FamilyInvite(Base):
    __tablename__ = "family_invites"

    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(
        ForeignKey("families.id"), index=True
    )
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # Целевая роль приглашённого. OWNER через invite запрещён (валидируется в сервисе).
    role: Mapped[Role] = mapped_column(SAEnum(Role, name="invite_role"))
    status: Mapped[InviteStatus] = mapped_column(
        SAEnum(InviteStatus, name="invite_status"),
        default=InviteStatus.PENDING,
    )
    single_use: Mapped[bool] = mapped_column(default=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
