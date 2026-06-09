from fastapi import APIRouter

from app.api.routers import (
    admin,
    auth,
    families,
    invites,
    notifications,
    push,
    safety,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(families.router)
api_router.include_router(invites.router)
api_router.include_router(safety.router)
api_router.include_router(notifications.router)
api_router.include_router(push.router)
api_router.include_router(admin.router)
