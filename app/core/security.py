from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
from datetime import timedelta

from app.core.config import get_settings
from app.core.timeutils import utcnow

# Безопасность реализована на stdlib (без внешних зависимостей passlib/jose),
# чтобы MVP запускался без дополнительного окружения.
#
# - Пароли: PBKDF2-HMAC-SHA256 с солью.
# - Токены: компактный подписанный токен (HMAC-SHA256) с полезной нагрузкой.

_PBKDF2_ROUNDS = 240_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${_PBKDF2_ROUNDS}${_b64e(salt)}${_b64e(dk)}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algo, rounds_s, salt_b64, hash_b64 = encoded.split("$")
        if algo != "pbkdf2_sha256":
            return False
        rounds = int(rounds_s)
        salt = _b64d(salt_b64)
        expected = _b64d(hash_b64)
    except (ValueError, TypeError):
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
    return hmac.compare_digest(dk, expected)


def create_access_token(user_id: int) -> str:
    settings = get_settings()
    exp = utcnow() + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": str(user_id), "exp": int(exp.timestamp())}
    payload_b64 = _b64e(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = _sign(payload_b64, settings.jwt_secret)
    return f"{payload_b64}.{sig}"


def decode_access_token(token: str) -> int | None:
    settings = get_settings()
    try:
        payload_b64, sig = token.split(".")
    except ValueError:
        return None
    expected_sig = _sign(payload_b64, settings.jwt_secret)
    if not hmac.compare_digest(sig, expected_sig):
        return None
    try:
        payload = json.loads(_b64d(payload_b64))
    except (ValueError, TypeError):
        return None
    if int(payload.get("exp", 0)) < int(utcnow().timestamp()):
        return None
    sub = payload.get("sub")
    if sub is None:
        return None
    try:
        return int(sub)
    except (TypeError, ValueError):
        return None


def generate_invite_code() -> str:
    """URL-безопасный случайный код приглашения."""
    return secrets.token_urlsafe(16)


def _sign(data_b64: str, secret: str) -> str:
    mac = hmac.new(secret.encode("utf-8"), data_b64.encode("utf-8"), hashlib.sha256)
    return _b64e(mac.digest())


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64d(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)
