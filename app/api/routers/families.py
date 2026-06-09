from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.deps import CurrentUser, DbSession
from app.core.pagination import Page, PageParams, page_params
from app.modules.family_core import service as core
from app.modules.family_messaging import service as messaging
from app.modules.family_safety import service as safety
from app.schemas.family import FamilyCreate, FamilyOut
from app.schemas.invite import InviteCreate, InviteOut
from app.schemas.member import MemberOut, MemberRoleUpdate
from app.schemas.message import MessageCreate, MessageOut
from app.schemas.safety import SafetyEventOut, SosIn, StatusIn

router = APIRouter(tags=["families"])

Pagination = Annotated[PageParams, Depends(page_params)]


# --------------------------------------------------------------- families ----
@router.post("/families", response_model=FamilyOut, status_code=status.HTTP_201_CREATED)
def create_family(payload: FamilyCreate, user: CurrentUser, db: DbSession):
    return core.create_family(db, user_id=user.id, name=payload.name)


@router.get("/families", response_model=list[FamilyOut])
def list_families(user: CurrentUser, db: DbSession):
    return core.list_families(db, user_id=user.id)


@router.get("/families/{family_id}", response_model=FamilyOut)
def get_family(family_id: int, user: CurrentUser, db: DbSession):
    return core.get_family(db, family_id=family_id, user_id=user.id)


# ----------------------------------------------------------------- invites ----
@router.post(
    "/families/{family_id}/invites",
    response_model=InviteOut,
    status_code=status.HTTP_201_CREATED,
)
def create_invite(
    family_id: int, payload: InviteCreate, user: CurrentUser, db: DbSession
):
    return core.create_invite(
        db,
        family_id=family_id,
        user_id=user.id,
        role=payload.role,
        ttl_hours=payload.ttl_hours,
    )


@router.get("/families/{family_id}/invites", response_model=list[InviteOut])
def list_invites(family_id: int, user: CurrentUser, db: DbSession):
    return core.list_invites(db, family_id=family_id, user_id=user.id)


@router.delete(
    "/families/{family_id}/invites/{invite_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def revoke_invite(family_id: int, invite_id: int, user: CurrentUser, db: DbSession):
    core.revoke_invite(
        db, family_id=family_id, user_id=user.id, invite_id=invite_id
    )
    return None


@router.post(
    "/families/{family_id}/leave", status_code=status.HTTP_204_NO_CONTENT
)
def leave_family(family_id: int, user: CurrentUser, db: DbSession):
    core.leave_family(db, family_id=family_id, user_id=user.id)
    return None


# ----------------------------------------------------------------- members ----
@router.get("/families/{family_id}/members", response_model=list[MemberOut])
def list_members(family_id: int, user: CurrentUser, db: DbSession):
    return core.list_members(db, family_id=family_id, user_id=user.id)


@router.patch(
    "/families/{family_id}/members/{member_id}", response_model=MemberOut
)
def update_member(
    family_id: int,
    member_id: int,
    payload: MemberRoleUpdate,
    user: CurrentUser,
    db: DbSession,
):
    return core.update_member_role(
        db,
        family_id=family_id,
        actor_user_id=user.id,
        member_id=member_id,
        new_role=payload.role,
    )


@router.delete(
    "/families/{family_id}/members/{member_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_member(family_id: int, member_id: int, user: CurrentUser, db: DbSession):
    core.remove_member(
        db, family_id=family_id, actor_user_id=user.id, member_id=member_id
    )
    return None


# ---------------------------------------------------------------- messages ----
@router.get("/families/{family_id}/messages", response_model=Page[MessageOut])
def list_messages(
    family_id: int, user: CurrentUser, db: DbSession, page: Pagination
):
    # Доступ к чату только членам семьи + право chat.read.
    from app.modules.family_core.access import require_member, require_permission
    from app.permissions import Permission

    member = require_member(db, family_id, user.id)
    require_permission(member, Permission.CHAT_READ)
    items, total = messaging.list_messages(
        db, family_id=family_id, limit=page.limit, offset=page.offset
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@router.post(
    "/families/{family_id}/messages",
    response_model=MessageOut,
    status_code=status.HTTP_201_CREATED,
)
def post_message(
    family_id: int, payload: MessageCreate, user: CurrentUser, db: DbSession
):
    from app.modules.family_core.access import require_member, require_permission
    from app.permissions import Permission

    member = require_member(db, family_id, user.id)
    require_permission(member, Permission.CHAT_WRITE)
    return messaging.post_text_message(
        db, family_id=family_id, sender_id=user.id, body=payload.body
    )


# ------------------------------------------------------------------ safety ----
@router.post(
    "/families/{family_id}/safety/sos",
    response_model=SafetyEventOut,
    status_code=status.HTTP_201_CREATED,
)
def create_sos(family_id: int, payload: SosIn, user: CurrentUser, db: DbSession):
    return safety.create_sos(
        db,
        family_id=family_id,
        user_id=user.id,
        dedup_key=payload.dedup_key,
        note=payload.note,
        lat=payload.lat,
        lon=payload.lon,
    )


@router.post(
    "/families/{family_id}/safety/status",
    response_model=SafetyEventOut,
    status_code=status.HTTP_201_CREATED,
)
def set_status(family_id: int, payload: StatusIn, user: CurrentUser, db: DbSession):
    return safety.set_status(
        db, family_id=family_id, user_id=user.id, status_type=payload.type
    )


@router.get(
    "/families/{family_id}/safety-events", response_model=Page[SafetyEventOut]
)
def list_safety_events(
    family_id: int, user: CurrentUser, db: DbSession, page: Pagination
):
    items, total = safety.list_events(
        db, family_id=family_id, user_id=user.id, limit=page.limit, offset=page.offset
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}
