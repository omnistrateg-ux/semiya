from __future__ import annotations

from fastapi import APIRouter, File, UploadFile, status
from sqlalchemy import select

from app.core.config import get_settings
from app.core.deps import CurrentUser, DbSession
from app.core.errors import bad_request, unauthorized
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.modules.family_auth import service as auth_service
from app.modules.superadmin import service as admin_service
from app.schemas.auth import (
    ChangePasswordIn,
    ForgotPasswordIn,
    LoginIn,
    RegisterIn,
    ResetPasswordIn,
    TokenOut,
    UpdateProfileIn,
    UserOut,
)

router = APIRouter(tags=["auth"])


@router.post("/auth/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, db: DbSession) -> User:
    exists = db.execute(
        select(User).where(User.email == payload.email)
    ).scalar_one_or_none()
    if exists is not None:
        raise bad_request("Email already registered")
    user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        display_name=payload.display_name,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/auth/login", response_model=TokenOut)
def login(payload: LoginIn, db: DbSession) -> TokenOut:
    user = db.execute(
        select(User).where(User.email == payload.email)
    ).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise unauthorized("Invalid credentials")
    if not user.is_active:
        raise unauthorized("Account is blocked")
    # Bootstrap: email из FAMILY_CELL_SUPERADMIN_EMAILS получает права суперадмина.
    admin_service.bootstrap_superadmin(db, user)
    return TokenOut(access_token=create_access_token(user.id))


@router.get("/auth/me", response_model=UserOut)
def me(current_user: CurrentUser) -> User:
    return current_user


@router.patch("/auth/me", response_model=UserOut)
def update_profile(
    payload: UpdateProfileIn, current_user: CurrentUser, db: DbSession
) -> User:
    return auth_service.update_profile(
        db, user=current_user, display_name=payload.display_name
    )


@router.post("/auth/me/avatar", response_model=UserOut)
async def upload_avatar(
    current_user: CurrentUser, db: DbSession, file: UploadFile = File(...)
) -> User:
    # Ограничиваем чтение размером из настроек (+1 байт для детекции превышения).
    limit = get_settings().avatar_max_bytes
    content = await file.read(limit + 1)
    return auth_service.set_avatar(
        db, user=current_user, content=content, content_type=file.content_type
    )


@router.post("/auth/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    payload: ChangePasswordIn, current_user: CurrentUser, db: DbSession
) -> None:
    auth_service.change_password(
        db,
        user=current_user,
        current_password=payload.current_password,
        new_password=payload.new_password,
    )


@router.post("/auth/forgot-password", status_code=status.HTTP_204_NO_CONTENT)
def forgot_password(payload: ForgotPasswordIn, db: DbSession) -> None:
    """Всегда 204 — существование email не раскрывается."""
    auth_service.request_password_reset(db, email=payload.email)


@router.post("/auth/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(payload: ResetPasswordIn, db: DbSession) -> None:
    auth_service.reset_password(
        db, token=payload.token, new_password=payload.new_password
    )
