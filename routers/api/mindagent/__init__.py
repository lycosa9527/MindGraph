"""Independent authenticated MindAgent API; no external workflow or history provider."""

from fastapi import APIRouter, Depends, HTTPException, Response

from models.domain.auth import User
from utils.auth import get_current_user
from utils.auth.roles import is_student

from . import chat, diagrams, library, ops


async def _teacher(response: Response, user: User = Depends(get_current_user)) -> None:
    """Keep the teacher workspace private and out of shared HTTP caches."""
    if is_student(user):
        raise HTTPException(403, "Teacher access required")
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/mindagent", tags=["mindagent"], dependencies=[Depends(_teacher)])
router.include_router(chat.router)
router.include_router(library.router)
router.include_router(diagrams.router)
router.include_router(ops.router)
