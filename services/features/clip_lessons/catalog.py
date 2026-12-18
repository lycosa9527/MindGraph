"""Shared clip-teaching courses on COS.

The catalog is ``shared/clip-teaching/catalog.json``. It is not passed through
the per-server prefix, so every deployment plays the same videos. Each
organization gets its own lesson row; comments stay in that organization.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import TypedDict
from uuid import UUID, uuid5

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.clip_lesson import ClipLesson, ClipLessonSlice
from services.features.clip_lessons import storage
from services.features.clip_lessons.errors import ClipLessonError
from services.features.clip_lessons.rules import normalize_title
from services.utils.error_types import SQLAlchemyError
from services.utils.tencent_cos_client import get_object_bytes
from utils.auth.role_constants import SCHOOL_ADMIN_ROLES
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)

CATALOG_OBJECT_KEY = "shared/clip-teaching/catalog.json"
_NS = UUID("8f1c0c2e-6a4b-4d3e-9c21-0a1b2c3d4e5f")
_MAX_BYTES = 256 * 1024
_MAX_LESSONS = 40
_CACHE_SECONDS = 30.0
_LOCK = asyncio.Lock()
_FETCH_LOCK = Lock()


class SharedClip(TypedDict):
    """One recording every server can play."""

    id: str
    title: str
    object_key: str
    sort_order: int


class _CatalogCache:
    """Last catalog read. ``None`` means this process has not fetched yet."""

    __slots__ = ("lessons", "stored_at")

    def __init__(self) -> None:
        self.lessons: list[SharedClip] | None = None
        self.stored_at = 0.0


_CACHE = _CatalogCache()


def clear_shared_clip_cache() -> None:
    """Drop the in-process copy. Tests start from an empty cache."""
    with _FETCH_LOCK:
        _CACHE.lessons = None
        _CACHE.stored_at = 0.0


def org_lesson_id(organization_id: int, catalog_id: str) -> str:
    """Stable lesson id for one organization copy of a shared recording."""
    return str(uuid5(_NS, f"{int(organization_id)}:{catalog_id}"))


def shared_video_key(catalog_id: str) -> str:
    """Logical key for the shared MP4. The hex-suffixed name is a private upload."""
    return f"clip-lessons/{catalog_id}/video.mp4"


def parse_shared_clips(raw: bytes) -> list[SharedClip]:
    """Read the catalog. A bad payload is an empty list, not a partial library."""
    if len(raw) > _MAX_BYTES:
        return []
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        return []
    if not isinstance(payload, dict):
        return []
    rows = payload.get("lessons")
    if not isinstance(rows, list) or len(rows) > _MAX_LESSONS:
        return []
    lessons: list[SharedClip] = []
    seen: set[str] = set()
    for row in rows:
        item = _lesson(row)
        if item is None or item["id"] in seen:
            return []
        seen.add(item["id"])
        lessons.append(item)
    lessons.sort(key=lambda item: item["sort_order"])
    return lessons


def _lesson(row: object) -> SharedClip | None:
    if not isinstance(row, dict):
        return None
    raw_id = row.get("id")
    if not isinstance(raw_id, str):
        return None
    try:
        catalog_id = str(UUID(raw_id))
    except ValueError:
        return None
    if catalog_id != raw_id:
        return None
    title = row.get("title")
    if not isinstance(title, str):
        return None
    title = title.strip()
    if not title or len(title) > 200:
        return None
    if row.get("object_key") != shared_video_key(catalog_id):
        return None
    order = row.get("sort_order", 0)
    if isinstance(order, bool) or not isinstance(order, int) or not 0 <= order <= 1000:
        return None
    return {"id": catalog_id, "title": title, "object_key": shared_video_key(catalog_id), "sort_order": order}


def load_shared_clips() -> list[SharedClip]:
    """The shared catalog, cached briefly so a page load does not hit COS twice."""
    with _FETCH_LOCK:
        now = time.monotonic()
        if _CACHE.lessons is not None and now - _CACHE.stored_at < _CACHE_SECONDS:
            return _CACHE.lessons
        raw = get_object_bytes(CATALOG_OBJECT_KEY, max_bytes=_MAX_BYTES + 1, log_prefix="[ClipLesson]")
        lessons = [] if not raw else parse_shared_clips(raw)
        _CACHE.lessons = lessons
        _CACHE.stored_at = now
        return lessons


async def ensure_shared_lessons(organization_id: int, viewer_id: int, viewer_is_admin: bool) -> None:
    """Copy missing shared recordings into this organization. Existing rows stay put."""
    if storage.uses_local_disk():
        return
    try:
        lessons = await asyncio.to_thread(load_shared_clips)
        if not lessons:
            return
        async with _LOCK:
            async with system_rls_session() as db:
                await _mirror(db, organization_id, viewer_id, viewer_is_admin, lessons)
                await db.commit()
    except (OSError, SQLAlchemyError, ValueError, ClipLessonError) as exc:
        logger.warning("[ClipLesson] Shared catalog was not mirrored: %s", exc)


async def _mirror(
    db: AsyncSession,
    organization_id: int,
    viewer_id: int,
    viewer_is_admin: bool,
    lessons: list[SharedClip],
) -> None:
    owner_id = viewer_id if viewer_is_admin else await _school_admin_id(db, organization_id) or viewer_id
    wanted = {item["id"]: org_lesson_id(organization_id, item["id"]) for item in lessons}
    found = set(await db.scalars(select(ClipLesson.id).where(ClipLesson.id.in_(wanted.values()))))
    base = datetime.now(UTC)
    for item in lessons:
        lesson_id = wanted[item["id"]]
        if lesson_id in found:
            continue
        stamp = base - timedelta(seconds=item["sort_order"])
        title = normalize_title(item["title"])
        db.add(
            ClipLesson(
                id=lesson_id,
                organization_id=organization_id,
                owner_id=owner_id,
                title=title,
                revision=1,
                source_version=1,
                local_video_key=item["object_key"],
                trim_start_ms=0,
                preview_status="none",
                created_at=stamp,
                updated_at=stamp,
            )
        )
        db.add(
            ClipLessonSlice(
                id=str(uuid5(_NS, f"slice:{lesson_id}")),
                lesson_id=lesson_id,
                position=0,
                title=title,
                start_ms=0,
                end_ms=None,
            )
        )


async def _school_admin_id(db: AsyncSession, organization_id: int) -> int | None:
    found = await db.scalar(
        select(User.id)
        .where(User.organization_id == organization_id, User.role.in_(tuple(SCHOOL_ADMIN_ROLES)))
        .order_by(User.id)
        .limit(1)
    )
    if found is None:
        return None
    return int(found)
