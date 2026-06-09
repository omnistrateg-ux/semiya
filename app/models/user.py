from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, false, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.timeutils import utcnow


class User(Base):
    """Единственная модель пользователя в системе."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(120))
    # Имя файла аватара в каталоге media/avatars (без пути). NULL — нет фото.
    avatar_path: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Платформенный суперадмин (доступ к SuperAdmin Console над всеми семьями).
    is_superadmin: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    # Активен ли аккаунт. Заблокированный (False) не может войти и пользоваться API.
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )

    @property
    def avatar_url(self) -> str | None:
        """Публичный URL аватара для API/UI (None, если фото не загружено)."""
        if not self.avatar_path:
            return None
        return f"/media/avatars/{self.avatar_path}"
