"""Download one course as a SCORM 1.2 package."""

from __future__ import annotations

import asyncio
import logging
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response

from models.domain.auth import User
from models.domain.training import TrainingCourse
from services.features.training.courses.published import is_published
from services.features.training.courses.repository import get_course
from services.features.training.courses.scorm_pack import (
    assemble_scorm_zip,
    referenced_asset_ids,
    referenced_roles,
)
from services.features.training.courses.serialize import serialize_course
from services.features.training.permissions import can_edit_training_course
from services.features.training.roles.catalog import packed_role_file
from services.features.training.storage.backend import get_bytes
from services.features.training.training_logger import bilingual_label, log_training
from utils.auth import get_current_user
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)

router = APIRouter()


def _require_author(user: User) -> None:
    if not can_edit_training_course(user):
        raise HTTPException(status_code=403, detail="Training author access required")


def scorm_content_disposition(title: str) -> str:
    """ASCII fallback plus the real title for browsers that accept UTF-8 names."""
    cleaned = "".join(" " if char in '\\/:*?"<>|' else char for char in title).strip()
    filename = f"{cleaned or 'course'}.zip"
    ascii_stem = filename.encode("ascii", "ignore").decode("ascii")
    ascii_stem = "".join(char if char.isalnum() or char in " ._-" else "" for char in ascii_stem).strip(" ._")
    ascii_name = f"{ascii_stem or 'course'}.zip"
    if ascii_name.lower().endswith(".zip.zip"):
        ascii_name = "course.zip"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"


def _read_roles(role_ids: set[str]) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    for role_id in role_ids:
        path = packed_role_file(role_id)
        if path is None:
            continue
        try:
            found[role_id] = path.read_bytes()
        except OSError:
            continue
    return found


async def _asset_bytes(course: TrainingCourse, wanted: set[str]) -> dict[str, tuple[bytes, str, str]]:
    """Only files the published slides use. Replaced uploads stay out of the zip."""
    found: dict[str, tuple[bytes, str, str]] = {}
    for asset in course.assets:
        if asset.id not in wanted:
            continue
        data = await get_bytes(asset.logical_key)
        if data is None:
            continue
        found[asset.id] = (data, asset.mime or "application/octet-stream", asset.logical_key)
    return found


@router.get("/courses/{course_id}/scorm")
async def download_training_scorm(
    course_id: str,
    current_user: User = Depends(get_current_user),
) -> Response:
    """SCORM 1.2 zip of the published course. The player skips hidden slides."""
    _require_author(current_user)
    async with system_rls_session() as db:
        course = await get_course(db, course_id)
        if course is None:
            raise HTTPException(status_code=404, detail="Course not found")
        if not is_published(course):
            raise HTTPException(status_code=409, detail="Course is not published")
        serialized: dict[str, Any] = serialize_course(course, locale="zh", published=True)
        cover_id = course.cover_asset_id
        steps = [step for step in serialized.get("steps") or [] if isinstance(step, dict)]
        asset_bytes = await _asset_bytes(course, referenced_asset_ids(steps, cover_id))
        title = bilingual_label(course.title)
    role_bytes = await asyncio.to_thread(_read_roles, referenced_roles(steps))
    blob = assemble_scorm_zip(
        serialized,
        cover_id=cover_id,
        asset_bytes=asset_bytes,
        role_bytes=role_bytes,
    )
    log_training(
        logger,
        "course_scorm_exported",
        actor_id=int(current_user.id),
        course_id=course_id,
        title=title,
        bytes=len(blob),
    )
    return Response(
        content=blob,
        media_type="application/zip",
        headers={
            "Content-Disposition": scorm_content_disposition(title),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
