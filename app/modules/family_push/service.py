from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.push import PushSubscription
from app.modules.family_push.sender import (
    PushGone,
    get_push_sender,
)


def subscribe(
    db: Session, *, user_id: int, endpoint: str, p256dh: str, auth: str
) -> PushSubscription:
    """Сохранить/обновить подписку устройства (по уникальному endpoint)."""
    sub = db.execute(
        select(PushSubscription).where(PushSubscription.endpoint == endpoint)
    ).scalar_one_or_none()
    if sub is None:
        sub = PushSubscription(
            user_id=user_id, endpoint=endpoint, p256dh=p256dh, auth=auth
        )
        db.add(sub)
    else:
        # Тот же endpoint мог перейти к другому пользователю/ключам — обновляем.
        sub.user_id = user_id
        sub.p256dh = p256dh
        sub.auth = auth
    db.commit()
    db.refresh(sub)
    return sub


def unsubscribe(db: Session, *, user_id: int, endpoint: str) -> None:
    db.execute(
        delete(PushSubscription).where(
            PushSubscription.endpoint == endpoint,
            PushSubscription.user_id == user_id,
        )
    )
    db.commit()


def push_to_users(
    db: Session,
    *,
    user_ids: Iterable[int],
    title: str,
    body: str,
    url: str = "/",
) -> None:
    """Отправить web-push набору пользователей (best-effort).

    Ошибки отдельных подписок не прерывают рассылку; «мёртвые» подписки
    (404/410) удаляются. Вызывается ПОСЛЕ коммита бизнес-операции.
    """
    ids = list({uid for uid in user_ids})
    if not ids:
        return
    subs = db.execute(
        select(PushSubscription).where(PushSubscription.user_id.in_(ids))
    ).scalars().all()
    if not subs:
        return

    sender = get_push_sender()
    payload = {"title": title, "body": body, "url": url}
    dead: list[int] = []
    for sub in subs:
        info = {
            "endpoint": sub.endpoint,
            "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
        }
        try:
            sender.send(subscription=info, payload=payload)
        except PushGone:
            dead.append(sub.id)
        except Exception:
            # Сетевые и прочие ошибки не должны влиять на основной поток.
            pass

    if dead:
        db.execute(
            delete(PushSubscription).where(PushSubscription.id.in_(dead))
        )
        db.commit()
