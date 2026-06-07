from __future__ import annotations

from fastapi import APIRouter

from app.core.deps import CurrentUser, DbSession
from app.modules.family_safety import service as safety
from app.schemas.safety import SafetyEventOut

router = APIRouter(tags=["safety"])


@router.post("/safety-events/{event_id}/ack", response_model=SafetyEventOut)
def ack_event(event_id: int, user: CurrentUser, db: DbSession):
    return safety.ack_event(db, event_id=event_id, user_id=user.id)


@router.post("/safety-events/{event_id}/resolve", response_model=SafetyEventOut)
def resolve_event(event_id: int, user: CurrentUser, db: DbSession):
    return safety.resolve_event(db, event_id=event_id, user_id=user.id)


@router.post("/safety-events/{event_id}/cancel", response_model=SafetyEventOut)
def cancel_event(event_id: int, user: CurrentUser, db: DbSession):
    # Отмена собственного активного SOS (CHILD/ELDER в пределах окна отмены).
    return safety.cancel_own_event(db, event_id=event_id, user_id=user.id)
