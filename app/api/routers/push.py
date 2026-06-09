from __future__ import annotations

from fastapi import APIRouter, status

from app.core.config import get_settings
from app.core.deps import CurrentUser, DbSession
from app.modules.family_push import service as push
from app.schemas.push import PushSubscribeIn, PushUnsubscribeIn, VapidKeyOut

router = APIRouter(tags=["push"])


@router.get("/push/vapid-public-key", response_model=VapidKeyOut)
def vapid_public_key() -> VapidKeyOut:
    """Публичный VAPID-ключ для подписки на клиенте (None, если push выключен)."""
    return VapidKeyOut(public_key=get_settings().vapid_public_key)


@router.post("/push/subscribe", status_code=status.HTTP_204_NO_CONTENT)
def subscribe(payload: PushSubscribeIn, user: CurrentUser, db: DbSession) -> None:
    push.subscribe(
        db,
        user_id=user.id,
        endpoint=payload.endpoint,
        p256dh=payload.keys.p256dh,
        auth=payload.keys.auth,
    )


@router.post("/push/unsubscribe", status_code=status.HTTP_204_NO_CONTENT)
def unsubscribe(
    payload: PushUnsubscribeIn, user: CurrentUser, db: DbSession
) -> None:
    push.unsubscribe(db, user_id=user.id, endpoint=payload.endpoint)
