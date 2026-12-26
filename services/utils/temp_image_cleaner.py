"""
Temporary Image Cleanup Service
================================

Background task to clean up old PNG files from temp_images/ directory.
Automatically removes local dingtalk_*.png and diagram_*.png files older
than 24 hours. COS copies stay so a later open can hydrate them.
Also drops seminar preview scratch once COS holds the original.

100% async implementation - all file operations use asyncio.
Compatible with Windows and Ubuntu when running under Uvicorn.

Uses Redis distributed lock to ensure only ONE worker cleans files.

@author lycosa9527
@made_by MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import asyncio
import logging
import os
import time
import uuid
from pathlib import Path
from typing import Optional

import aiofiles.os  # Async file system operations

try:
    from services.redis.redis_async_client import get_async_redis
    from services.redis.redis_client import is_redis_available

    _REDIS_AVAILABLE = True
except ImportError:
    get_async_redis = None
    is_redis_available = None
    _REDIS_AVAILABLE = False

from services.diagram.temp_image_storage import preview_png_safe_to_drop, temp_images_dir
from services.features.mindmate_seminar.background_files import STATIC_ROOT
from services.features.mindmate_seminar.seminar_cos_sync import sync_seminar_files_to_cos
from services.features.mindmate_seminar.seminar_file_storage import cleanup_seminar_disk_cache
from services.mind_classroom.temp_cleanup import cleanup_classroom_temp_files
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, FILE_IO_ERRORS, REDIS_ERRORS
from services.utils.infra_outage_log import (
    is_transient_connect_error,
    log_transient_failure,
    log_transient_recovery,
)

_TEMP_PNG_GLOBS = ("dingtalk_*.png", "diagram_*.png")

logger = logging.getLogger(__name__)
_OUTAGE_KEY = "cleanup.redis_lock"

# ============================================================================
# DISTRIBUTED LOCK FOR MULTI-WORKER COORDINATION
# ============================================================================
#
# Problem: Uvicorn does NOT set UVICORN_WORKER_ID automatically.
# All workers get default '0', causing all to run cleanup schedulers.
#
# Solution: Redis-based distributed lock ensures only ONE worker cleans files.
# Uses SETNX (SET if Not eXists) with TTL for crash safety.
#
# Key: cleanup:temp_images:lock
# Value: {worker_pid}:{uuid} (unique identifier per worker)
# TTL: 10 minutes (auto-release if worker crashes)
# ============================================================================

CLEANUP_LOCK_KEY = "cleanup:temp_images:lock"
CLEANUP_LOCK_TTL = 600  # 10 minutes - auto-release if worker crashes


class CleanupLockState:
    """Encapsulates cleanup lock state to avoid global variables."""

    def __init__(self):
        """init  ."""
        self.lock_id: Optional[str] = None

    def generate_lock_id(self) -> str:
        """Generate unique lock ID for this worker: {pid}:{uuid}"""
        if self.lock_id is None:
            self.lock_id = f"{os.getpid()}:{uuid.uuid4().hex[:8]}"
        return self.lock_id

    def get_lock_id(self) -> Optional[str]:
        """Get current lock ID."""
        return self.lock_id

    def set_lock_id(self, lock_id: str) -> None:
        """Set lock ID."""
        self.lock_id = lock_id


_cleanup_lock_state = CleanupLockState()


async def refresh_cleanup_lock() -> bool:
    """
    Refresh the cleanup lock TTL if held by this worker.

    Uses atomic Lua script to check-and-refresh in one operation,
    preventing race conditions where lock could be lost between check and refresh.

    Returns:
        True if lock refreshed, False if not held by this worker
    """
    if not _REDIS_AVAILABLE:
        return False

    if not is_redis_available or not is_redis_available():
        return False

    lock_id = _cleanup_lock_state.get_lock_id()
    if lock_id is None:
        return False

    if not get_async_redis:
        return False

    redis = get_async_redis()
    if not redis:
        return False

    try:
        lua_script = """
        if redis.call("get", KEYS[1]) == ARGV[1] then
            redis.call("expire", KEYS[1], ARGV[2])
            return 1
        else
            return 0
        end
        """
        result = await redis.eval(lua_script, 1, CLEANUP_LOCK_KEY, lock_id, CLEANUP_LOCK_TTL)

        if result == 1:
            return True
        holder = await redis.get(CLEANUP_LOCK_KEY)
        logger.debug("[Cleanup] Lock lost! Holder: %s, our ID: %s", holder, lock_id)
        return False

    except REDIS_ERRORS as e:
        logger.debug("[Cleanup] Lock refresh failed: %s", e)
        return False


async def acquire_cleanup_lock() -> bool:
    """
    Attempt to acquire the cleanup lock.

    Uses Redis SETNX for atomic lock acquisition.
    Only ONE worker across all processes can hold this lock.

    Returns:
        True if lock acquired (this worker should clean files)
        False if lock held by another worker
    """
    if not _REDIS_AVAILABLE:
        # Redis not available, assume single worker mode
        return True

    if not is_redis_available or not is_redis_available():
        # No Redis = single worker mode, proceed
        logger.debug("[Cleanup] Redis unavailable, assuming single worker mode")
        return True

    if not get_async_redis:
        return True  # Fallback to single worker mode

    redis = get_async_redis()
    if not redis:
        return True  # Fallback to single worker mode

    try:
        lock_id = _cleanup_lock_state.generate_lock_id()

        acquired = await redis.set(
            CLEANUP_LOCK_KEY,
            lock_id,
            nx=True,
            ex=CLEANUP_LOCK_TTL,
        )
        log_transient_recovery(logger, _OUTAGE_KEY, "[Cleanup] Redis lock recovered")

        if acquired:
            logger.debug("[Cleanup] Lock acquired by this worker (id=%s)", lock_id)
            return True
        holder = await redis.get(CLEANUP_LOCK_KEY)
        logger.info(
            "[Cleanup] Another worker holds the cleanup lock (holder=%s), skipping cleanup",
            holder,
        )
        return False

    except REDIS_ERRORS as e:
        if is_transient_connect_error(e):
            log_transient_failure(
                logger,
                _OUTAGE_KEY,
                "[Cleanup] Lock acquisition deferred; Redis unreachable, proceeding anyway",
                e,
            )
        else:
            logger.warning("[Cleanup] Lock acquisition failed: %s, proceeding anyway", e)
        return True  # On error, proceed (better to have duplicate than no cleanup)


async def cleanup_temp_images(max_age_seconds: int = 86400):
    """
    Remove dingtalk and diagram PNGs older than max_age_seconds from temp_images/.

    100% async implementation - uses aiofiles.os for non-blocking file operations.

    Args:
        max_age_seconds: Maximum age in seconds (default 24 hours)

    Returns:
        Number of files deleted
    """
    temp_dir = temp_images_dir()

    if not temp_dir.exists():
        # Silently skip if directory doesn't exist - nothing to clean
        return 0

    current_time = time.time()
    deleted_count = 0

    try:
        # Use asyncio to run blocking glob operation in thread pool
        files: list[Path] = []
        for pattern in _TEMP_PNG_GLOBS:
            files.extend(await asyncio.to_thread(list, temp_dir.glob(pattern)))

        for file_path in files:
            # Get file stats asynchronously
            try:
                stat_result = await aiofiles.os.stat(file_path)
                file_age = current_time - stat_result.st_mtime

                if file_age > max_age_seconds:
                    try:
                        if not await asyncio.to_thread(preview_png_safe_to_drop, file_path.name, file_path):
                            continue
                        # Delete file asynchronously (non-blocking)
                        await aiofiles.os.remove(file_path)
                        deleted_count += 1
                        logger.debug(
                            "Deleted expired image: %s (age: %.1fh)",
                            file_path.name,
                            file_age / 3600,
                        )
                    except FILE_IO_ERRORS as e:
                        logger.error("Failed to delete %s: %s", file_path.name, e)
            except FILE_IO_ERRORS as e:
                logger.error("Failed to stat %s: %s", file_path.name, e)

        if deleted_count > 0:
            logger.info("Temp image cleanup: Deleted %d expired files", deleted_count)
        else:
            logger.debug("Temp image cleanup: No expired files found")

        return deleted_count

    except FILE_IO_ERRORS as e:
        logger.error("Temp image cleanup failed: %s", e, exc_info=True)
        return deleted_count


async def start_cleanup_scheduler(interval_hours: int = 1):
    """
    Run cleanup task periodically in background.

    Uses Redis distributed lock to ensure only ONE worker cleans files.
    This prevents multiple workers from cleaning the same files simultaneously.

    Args:
        interval_hours: How often to run cleanup (default: every 1 hour)
    """
    # Attempt to acquire distributed lock
    # Only ONE worker across all processes will succeed
    if not await acquire_cleanup_lock():
        # Lock acquisition already logged the skip message
        # Keep running but don't do anything - just monitor
        # If the lock holder dies, this worker can try to acquire on next check
        # Check every 5 minutes (lock TTL is 10 minutes, so 5 min is safe)
        while True:
            try:
                await asyncio.sleep(300)  # Check every 5 minutes (reduced from 1 minute)
                if await acquire_cleanup_lock():
                    logger.info("[Cleanup] Lock acquired, this worker will now clean temp images")
                    break
            except asyncio.CancelledError:
                logger.info("[Cleanup] Cleanup scheduler monitor stopped")
                return
            except BACKGROUND_INFRA_ERRORS as exc:
                logger.debug("Cleanup scheduler lock acquisition retry failed: %s", exc)

    # This worker holds the lock - run the scheduler
    interval_seconds = interval_hours * 3600
    logger.info("Starting temp image cleanup scheduler (every %dh)", interval_hours)

    while True:
        try:
            # Refresh lock before cleanup to prevent expiration
            if not await refresh_cleanup_lock():
                logger.debug("[Cleanup] Lost cleanup lock, stopping scheduler on this worker")
                if not await acquire_cleanup_lock():
                    await asyncio.sleep(300)
                    continue

            await cleanup_temp_images()
            await cleanup_classroom_temp_files()
            await sync_seminar_files_to_cos()
            await asyncio.to_thread(cleanup_seminar_disk_cache, STATIC_ROOT)
            await asyncio.sleep(interval_seconds)
        except asyncio.CancelledError:
            logger.info("[Cleanup] Cleanup scheduler stopped")
            break
        except BACKGROUND_INFRA_ERRORS as e:
            logger.error("Cleanup scheduler error: %s", e, exc_info=True)
            await asyncio.sleep(interval_seconds)
