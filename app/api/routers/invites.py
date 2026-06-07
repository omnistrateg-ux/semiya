from __future__ import annotations

from fastapi import APIRouter

from app.core.deps import CurrentUser, DbSession
from app.modules.family_core import service as core
from app.schemas.invite import InvitePublicOut
from app.schemas.member import MemberOut

router = APIRouter(tags=["invites"])


@router.get("/family-invites/{code}", response_model=InvitePublicOut)
def get_invite(code: str, user: CurrentUser, db: DbSession):
    return core.get_invite_by_code(db, code=code)


@router.post("/family-invites/{code}/accept", response_model=MemberOut)
def accept_invite(code: str, user: CurrentUser, db: DbSession):
    return core.accept_invite(db, code=code, user_id=user.id)
