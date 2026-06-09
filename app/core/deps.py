from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import not_found, unauthorized
from app.core.security import decode_access_token
from app.models.user import User

_bearer = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if credentials is None or not credentials.credentials:
        raise unauthorized()
    user_id = decode_access_token(credentials.credentials)
    if user_id is None:
        raise unauthorized("Invalid or expired token")
    user = db.get(User, user_id)
    if user is None:
        raise unauthorized("User not found")
    if not user.is_active:
        # Заблокированный аккаунт: действующие токены немедленно отклоняются.
        raise unauthorized("Account is blocked")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_superadmin(user: CurrentUser) -> User:
    # Не-суперадмину отдаём 404 (как и для чужих ресурсов) — не раскрываем
    # существование консоли управления.
    if not user.is_superadmin:
        raise not_found()
    return user


CurrentSuperadmin = Annotated[User, Depends(get_current_superadmin)]
