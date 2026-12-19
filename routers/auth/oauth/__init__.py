"""OAuth auth router package."""

from fastapi import APIRouter

from routers.auth.oauth.handoff import router as handoff_router
from routers.auth.oauth.router import router as oauth_router

router = APIRouter()
router.include_router(oauth_router)
router.include_router(handoff_router)

__all__ = ["router"]
