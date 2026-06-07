from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.errors import bad_request
from app.models.enums import MessageType
from app.models.messaging import Message
from app.modules.family_messaging.adapter import get_chat_adapter
from app.realtime.gateway import get_realtime_gateway


def post_text_message(
    db: Session, *, family_id: int, sender_id: int, body: str
) -> Message:
    text = (body or "").strip()
    if not text:
        raise bad_request("Message body must not be empty")
    adapter = get_chat_adapter()
    message = adapter.add_message(
        db,
        family_id=family_id,
        sender_id=sender_id,
        body=text,
        message_type=MessageType.TEXT,
    )
    db.commit()
    db.refresh(message)
    get_realtime_gateway().publish(
        family_id, "message.created", {"message_id": message.id}
    )
    return message


def post_system_message(db: Session, *, family_id: int, body: str) -> Message:
    """Системное сообщение (sender_id=None). Не коммитит — коммит у вызывающего."""
    adapter = get_chat_adapter()
    return adapter.add_message(
        db,
        family_id=family_id,
        sender_id=None,
        body=body,
        message_type=MessageType.SYSTEM,
    )


def list_messages(
    db: Session, *, family_id: int, limit: int, offset: int
) -> tuple[list[Message], int]:
    return get_chat_adapter().list_messages(
        db, family_id=family_id, limit=limit, offset=offset
    )
