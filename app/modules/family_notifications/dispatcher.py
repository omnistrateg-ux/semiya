from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy.orm import Session

from app.models.enums import NotificationType
from app.models.notification import Notification


def dispatch(
    db: Session,
    *,
    user_ids: Iterable[int],
    family_id: int,
    type: NotificationType,
    title: str,
    body: str = "",
    related_event_id: int | None = None,
) -> list[Notification]:
    """In-app рассылка уведомлений набору пользователей. Push НЕ выполняется.

    Не коммитит — коммит делает вызывающий сервис (атомарность с инцидентом).
    """
    created: list[Notification] = []
    for uid in user_ids:
        notif = Notification(
            user_id=uid,
            family_id=family_id,
            type=type,
            title=title,
            body=body,
            related_event_id=related_event_id,
        )
        db.add(notif)
        created.append(notif)
    return created
