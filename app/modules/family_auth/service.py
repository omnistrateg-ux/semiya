from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import bad_request
from app.core.security import hash_password, verify_password
from app.core.timeutils import ensure_utc, utcnow
from app.models.password_reset import PasswordResetToken
from app.models.user import User
from app.modules.family_email.sender import get_email_sender

# Допустимые типы изображений для аватара -> расширение файла.
_AVATAR_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}


def avatars_dir() -> Path:
    path = Path(get_settings().media_dir) / "avatars"
    path.mkdir(parents=True, exist_ok=True)
    return path


def update_profile(db: Session, *, user: User, display_name: str) -> User:
    clean = (display_name or "").strip()
    if not clean:
        raise bad_request("Display name must not be empty")
    user.display_name = clean
    db.commit()
    db.refresh(user)
    return user


def set_avatar(
    db: Session, *, user: User, content: bytes, content_type: str | None
) -> User:
    ext = _AVATAR_TYPES.get((content_type or "").split(";")[0].strip().lower())
    if ext is None:
        raise bad_request("Unsupported image type (allowed: jpeg, png, webp, gif)")
    if not content:
        raise bad_request("Empty file")
    if len(content) > get_settings().avatar_max_bytes:
        raise bad_request("Image is too large")

    directory = avatars_dir()
    filename = f"{user.id}_{secrets.token_hex(8)}{ext}"
    (directory / filename).write_bytes(content)

    old = user.avatar_path
    user.avatar_path = filename
    db.commit()
    db.refresh(user)

    # Старый файл удаляем после успешного коммита (не критично, если не выйдет).
    if old and old != filename:
        try:
            (directory / old).unlink(missing_ok=True)
        except OSError:
            pass
    return user


def change_password(
    db: Session, *, user: User, current_password: str, new_password: str
) -> None:
    if not verify_password(current_password, user.hashed_password):
        raise bad_request("Current password is incorrect")
    user.hashed_password = hash_password(new_password)
    db.commit()


def issue_reset_token(db: Session, *, user: User) -> tuple[str, datetime]:
    """Создать одноразовый токен сброса пароля для пользователя.

    Гасит прежние активные токены пользователя, коммитит и возвращает
    (сырой_токен, срок_действия). Переиспользуется самообслуживанием
    (request_password_reset) и SuperAdmin Console.
    """
    now = utcnow()
    # Старые активные токены пользователя гасим: действует только последний.
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )

    settings = get_settings()
    token = secrets.token_urlsafe(32)
    expires_at = now + timedelta(minutes=settings.reset_token_ttl_minutes)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=_hash_token(token),
            expires_at=expires_at,
        )
    )
    db.commit()
    return token, expires_at


def reset_link_for(token: str) -> str:
    """Полная ссылка для сброса пароля по сырому токену."""
    return f"{get_settings().base_url}/?reset={token}"


def request_password_reset(db: Session, *, email: str) -> None:
    """Выдать токен сброса и отправить ссылку на почту.

    Всегда завершается успешно — существование email не раскрывается.
    """
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None:
        return

    settings = get_settings()
    token, _ = issue_reset_token(db, user=user)

    link = reset_link_for(token)
    get_email_sender().send(
        to=user.email,
        subject="Сброс пароля — Семейная ячейка",
        body=(
            f"Здравствуйте, {user.display_name}!\n\n"
            f"Чтобы задать новый пароль, перейдите по ссылке:\n{link}\n\n"
            f"Ссылка одноразовая и действует {settings.reset_token_ttl_minutes} минут. "
            "Если вы не запрашивали сброс — просто проигнорируйте это письмо."
        ),
    )


def reset_password(db: Session, *, token: str, new_password: str) -> None:
    now = utcnow()
    record = db.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == _hash_token(token)
        )
    ).scalar_one_or_none()
    if (
        record is None
        or record.used_at is not None
        or ensure_utc(record.expires_at) <= now
    ):
        raise bad_request("Reset link is invalid or expired")

    # Атомарный одноразовый захват токена (защита от гонки).
    result = db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.id == record.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    if result.rowcount != 1:
        db.rollback()
        raise bad_request("Reset link is invalid or expired")

    user = db.get(User, record.user_id)
    user.hashed_password = hash_password(new_password)
    db.commit()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
