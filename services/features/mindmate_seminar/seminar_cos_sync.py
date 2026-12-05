"""Push seminar file bytes that still sit on disk up to COS.

Postgres names every shared file, chat chip, and artifact. A new upload writes
COS before the row is saved. This pass catches a copy that was written while
COS was off, or a mirror that failed, including rooms that have already ended.
Local cleanup runs only after this, and only for objects COS already holds.
A stale local file whose preview name does not fit on disk is deleted and not uploaded.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Optional

from sqlalchemy import select

from models.domain.mindmate_seminar import MindmateSeminarBackgroundFile
from services.features.mindmate_seminar.background_files import seminar_disk_path
from services.features.mindmate_seminar.seminar_file_storage import (
    cos_seminar_enabled,
    discard_overlong_seminar_copy,
    mirror_cached_preview_pdf_sync,
    mirror_local_seminar_file_sync,
    seminar_file_failure_reason,
    seminar_preview_basename,
    seminar_preview_name_overflows,
)
from services.utils.error_types import DATABASE_ERRORS, FILE_IO_ERRORS
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)

_PAGE_SIZE = 200
_PENDING: set[asyncio.Task[int]] = set()


def schedule_seminar_cos_sync(session_id: Optional[str] = None) -> None:
    """Mirror one room, or every room, without blocking the caller."""
    task = asyncio.create_task(
        sync_seminar_files_to_cos(session_id),
        name="seminar-cos-sync",
    )
    _PENDING.add(task)
    task.add_done_callback(_PENDING.discard)


def _log_mirror_skip(storage_key: str, exc: BaseException) -> None:
    logger.warning(
        "[Seminar/COS] mirror skipped key=%s reason=%s",
        storage_key,
        seminar_file_failure_reason(exc),
    )


def _drop_overlong_local_copy(storage_key: str, disk: Path) -> None:
    """Remove the local file. The sweep must not upload it."""
    removed = discard_overlong_seminar_copy(disk)
    if removed:
        logger.info(
            "[Seminar/COS] removed local copy key=%s reason=name_too_long files=%s",
            storage_key,
            removed,
        )


def mirror_seminar_disk_copy(storage_key: str, content_type: str) -> int:
    """Upload one stored file and its Office preview when they exist only on disk.

    A basename that cannot take ``.preview.pdf`` is not uploaded. Once that
    local copy is older than the cache window, it is deleted.
    """
    uploaded = 0
    disk = seminar_disk_path(storage_key)
    if disk is None:
        return uploaded
    if seminar_preview_name_overflows(disk.name):
        _drop_overlong_local_copy(storage_key, disk)
        return uploaded
    try:
        source_ready = disk.is_file()
    except OSError as exc:
        _log_mirror_skip(storage_key, exc)
        return uploaded
    if source_ready and mirror_local_seminar_file_sync(
        storage_key,
        disk,
        content_type=content_type,
    ):
        uploaded += 1
    preview = disk.with_name(seminar_preview_basename(disk.name))
    try:
        preview_ready = preview.is_file()
    except OSError as exc:
        _log_mirror_skip(storage_key, exc)
        return uploaded
    if not preview_ready:
        return uploaded
    try:
        if mirror_cached_preview_pdf_sync(storage_key, preview):
            uploaded += 1
    except FILE_IO_ERRORS as exc:
        _log_mirror_skip(storage_key, exc)
    return uploaded


async def sync_seminar_files_to_cos(session_id: Optional[str] = None) -> int:
    """Upload local seminar bytes Postgres still names. Returns how many objects were stored."""
    if not cos_seminar_enabled():
        return 0
    uploaded = 0
    offset = 0
    try:
        while True:
            async with system_rls_session() as db:
                stmt = (
                    select(
                        MindmateSeminarBackgroundFile.storage_key,
                        MindmateSeminarBackgroundFile.content_type,
                    )
                    .order_by(
                        MindmateSeminarBackgroundFile.created_at,
                        MindmateSeminarBackgroundFile.id,
                    )
                    .offset(offset)
                    .limit(_PAGE_SIZE)
                )
                if session_id:
                    stmt = stmt.where(MindmateSeminarBackgroundFile.session_id == session_id)
                rows = list((await db.execute(stmt)).all())
            if not rows:
                break
            for storage_key, content_type in rows:
                try:
                    uploaded += await asyncio.to_thread(
                        mirror_seminar_disk_copy,
                        str(storage_key),
                        str(content_type or ""),
                    )
                except FILE_IO_ERRORS as exc:
                    _log_mirror_skip(str(storage_key), exc)
            if len(rows) < _PAGE_SIZE:
                break
            offset += _PAGE_SIZE
    except DATABASE_ERRORS as exc:
        reason = seminar_file_failure_reason(exc)
        if isinstance(exc, OSError):
            logger.warning("[Seminar/COS] sync failed session=%s reason=%s", session_id or "*", reason)
        else:
            logger.warning(
                "[Seminar/COS] sync failed session=%s reason=%s detail=%s",
                session_id or "*",
                reason,
                exc,
            )
        return uploaded
    if uploaded:
        logger.info(
            "[Seminar/COS] mirrored %s object(s) session=%s",
            uploaded,
            session_id or "*",
        )
    return uploaded
