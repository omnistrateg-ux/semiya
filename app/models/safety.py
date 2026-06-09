from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    text,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.timeutils import utcnow
from app.models.enums import SafetyStatus, SafetyType


class SafetyEvent(Base):
    __tablename__ = "safety_events"
    __table_args__ = (
        # Идемпотентность SOS по dedup_key в рамках семьи, пока событие активно.
        Index(
            "uq_active_dedup",
            "family_id",
            "dedup_key",
            unique=True,
            sqlite_where=text("status = 'ACTIVE'"),
            postgresql_where=text("status = 'ACTIVE'"),
        ),
        Index("ix_safety_family_created", "family_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(
        ForeignKey("families.id"), index=True
    )
    type: Mapped[SafetyType] = mapped_column(SAEnum(SafetyType, name="safety_type"))
    status: Mapped[SafetyStatus] = mapped_column(
        SAEnum(SafetyStatus, name="safety_status"),
        default=SafetyStatus.ACTIVE,
    )
    triggered_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    dedup_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Координаты места SOS (опционально — если пользователь дал геодоступ).
    lat: Mapped[float | None] = mapped_column(nullable=True)
    lon: Mapped[float | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    cancel_deadline_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    acked_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    acked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolved_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    @property
    def map_url(self) -> str | None:
        """Ссылка на OpenStreetMap с меткой (если есть координаты)."""
        if self.lat is None or self.lon is None:
            return None
        return (
            f"https://www.openstreetmap.org/?mlat={self.lat}&mlon={self.lon}"
            f"#map=17/{self.lat}/{self.lon}"
        )
