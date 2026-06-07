from __future__ import annotations

from fastapi import HTTPException, status


class AppError(HTTPException):
    """Базовая ошибка приложения на основе HTTPException."""


def not_found(detail: str = "Not found") -> AppError:
    """404. Используется в т.ч. для чужих ресурсов (приватность вместо 403)."""
    return AppError(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


def forbidden(detail: str = "Forbidden") -> AppError:
    return AppError(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def bad_request(detail: str = "Bad request") -> AppError:
    return AppError(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def conflict(detail: str = "Conflict") -> AppError:
    return AppError(status_code=status.HTTP_409_CONFLICT, detail=detail)


def unauthorized(detail: str = "Not authenticated") -> AppError:
    return AppError(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )
