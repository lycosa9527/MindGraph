"""Superadmin mascot clips for a course slide."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from models.domain.auth import User
from services.features.training.courses.repository import get_course
from services.features.training.mascot_clip import (
    SCRIPT_LIMIT,
    clip_job,
    finish_clip_job,
    mascot_slugs,
    open_clip_job,
)
from utils.auth import get_current_user
from utils.auth.roles import is_superadmin
from utils.db.session_open import system_rls_session

router = APIRouter()


class MascotClipBody(BaseModel):
    """Which mascot acts out the pasted script."""

    course_id: str = Field(min_length=36, max_length=36)
    mascot: str = Field(min_length=1, max_length=32)
    script: str = Field(min_length=1, max_length=SCRIPT_LIMIT)


def _require_superadmin(user: User) -> None:
    if not is_superadmin(user):
        raise HTTPException(status_code=403, detail="superadmin_only")


@router.post("/mascot-clips")
async def start_mascot_clip(
    body: MascotClipBody,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Start a green-screen take. The browser polls until the clip is stored."""
    _require_superadmin(current_user)
    slug = body.mascot.strip()
    script = body.script.strip()
    if slug not in mascot_slugs():
        raise HTTPException(status_code=400, detail="unknown_mascot")
    if not script:
        raise HTTPException(status_code=400, detail="empty_script")
    async with system_rls_session() as db:
        course = await get_course(db, body.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    job_id = open_clip_job(int(current_user.id), body.course_id)
    asyncio.create_task(finish_clip_job(job_id, body.course_id, slug, script))
    return {"job_id": job_id}


@router.get("/mascot-clips/{job_id}")
async def read_mascot_clip(
    job_id: str,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Running, ready with the stored clip, or failed."""
    _require_superadmin(current_user)
    row = clip_job(job_id, int(current_user.id))
    if row is None:
        raise HTTPException(status_code=404, detail="not_found")
    payload: dict[str, str] = {"status": row["status"]}
    if row["status"] == "ready":
        payload["id"] = row.get("asset_id", "")
        payload["url"] = row.get("url", "")
    return payload
