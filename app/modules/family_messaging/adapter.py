from __future__ import annotations

from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import not_found
from app.models.enums import ConversationKind, MessageType
from app.models.messaging import Conversation, Message


class ChatAdapter(Protocol):
    """Интерфейс чата. Любая реализация ОБЯЗАНА изолировать данные по family_id."""

    def get_main_conversation(self, db: Session, family_id: int) -> Conversation:
        ...

    def add_message(
        self,
        db: Session,
        *,
        family_id: int,
        sender_id: int | None,
        body: str,
        message_type: MessageType = MessageType.TEXT,
    ) -> Message:
        ...

    def list_messages(
        self, db: Session, *, family_id: int, limit: int, offset: int
    ) -> tuple[list[Message], int]:
        ...


class FamilyChatAdapter:
    """Реализация чата с жёсткой изоляцией по family_id.

    Все запросы фильтруются по family_id; запись сообщения всегда привязана к
    MAIN-беседе именно этой семьи. Составной FK в БД дополнительно гарантирует,
    что message.family_id == conversation.family_id.
    """

    def get_main_conversation(self, db: Session, family_id: int) -> Conversation:
        conv = db.execute(
            select(Conversation).where(
                Conversation.family_id == family_id,
                Conversation.kind == ConversationKind.MAIN,
            )
        ).scalar_one_or_none()
        if conv is None:
            raise not_found("Conversation not found")
        return conv

    def ensure_main_conversation(self, db: Session, family_id: int) -> Conversation:
        conv = db.execute(
            select(Conversation).where(
                Conversation.family_id == family_id,
                Conversation.kind == ConversationKind.MAIN,
            )
        ).scalar_one_or_none()
        if conv is None:
            conv = Conversation(family_id=family_id, kind=ConversationKind.MAIN)
            db.add(conv)
            db.flush()
        return conv

    def add_message(
        self,
        db: Session,
        *,
        family_id: int,
        sender_id: int | None,
        body: str,
        message_type: MessageType = MessageType.TEXT,
    ) -> Message:
        conv = self.get_main_conversation(db, family_id)
        message = Message(
            family_id=family_id,
            conversation_id=conv.id,
            sender_id=sender_id,
            type=message_type,
            body=body,
        )
        db.add(message)
        db.flush()
        return message

    def list_messages(
        self, db: Session, *, family_id: int, limit: int, offset: int
    ) -> tuple[list[Message], int]:
        base = select(Message).where(Message.family_id == family_id)
        total = len(db.execute(base).scalars().all())
        items = (
            db.execute(
                base.order_by(Message.created_at.desc(), Message.id.desc())
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        return list(items), total


_adapter = FamilyChatAdapter()


def get_chat_adapter() -> FamilyChatAdapter:
    return _adapter
