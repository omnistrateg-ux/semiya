from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import bad_request
from app.models.enums import MemberStatus, MessageType
from app.models.family import FamilyMember
from app.models.messaging import Message
from app.models.user import User
from app.modules.family_messaging.adapter import get_chat_adapter
from app.modules.family_push import service as push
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

    # Push остальным активным участникам семьи (кроме автора).
    recipients = db.execute(
        select(FamilyMember.user_id).where(
            FamilyMember.family_id == family_id,
            FamilyMember.status == MemberStatus.ACTIVE,
            FamilyMember.user_id != sender_id,
        )
    ).scalars().all()
    sender = db.get(User, sender_id)
    sender_name = sender.display_name if sender else "Сообщение"
    preview = text if len(text) <= 120 else text[:117] + "…"
    push.push_to_users(
        db,
        user_ids=recipients,
        title=f"💬 {sender_name}",
        body=preview,
        url="/#view=chat",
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
