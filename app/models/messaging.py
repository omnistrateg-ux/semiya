from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Text,
    UniqueConstraint,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.timeutils import utcnow
from app.models.enums import ConversationKind, MessageType


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        # Нужно для составного внешнего ключа из messages (id, family_id).
        UniqueConstraint("id", "family_id", name="uq_conversation_id_family"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(
        ForeignKey("families.id"), index=True
    )
    kind: Mapped[ConversationKind] = mapped_column(
        SAEnum(ConversationKind, name="conversation_kind"),
        default=ConversationKind.MAIN,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        # DB-level гарантия: message.family_id == conversation.family_id.
        # Составной FK (conversation_id, family_id) -> conversations(id, family_id).
        ForeignKeyConstraint(
            ["conversation_id", "family_id"],
            ["conversations.id", "conversations.family_id"],
            name="fk_message_conversation_family",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # family_id ссылается на families напрямую и одновременно участвует в составном FK выше.
    family_id: Mapped[int] = mapped_column(
        ForeignKey("families.id"), index=True
    )
    conversation_id: Mapped[int] = mapped_column(index=True)
    sender_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )  # NULL для системных сообщений
    type: Mapped[MessageType] = mapped_column(
        SAEnum(MessageType, name="message_type"),
        default=MessageType.TEXT,
    )
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
