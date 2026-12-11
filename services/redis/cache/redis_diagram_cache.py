"""
Redis Diagram Cache
====================

Shared diagram storage using Redis with database persistence (write-through pattern).
Provides fast reads via Redis cache, immediate durability via database writes.

Features:
- Write-through pattern: Database first, then Redis cache (immediate durability)
- Redis for fast reads (cache-aside pattern)
- Database fallback for cache misses
- Tier-based per-user saved-diagram cap (trial schools: 20; paid tiers: unlimited)

Key Schema:
- diagram:{user_id}:{diagram_id} -> JSON diagram data
- diagrams:user:{user_id}:list -> Cached list for fast fetching
- diagrams:user:{user_id}:list:gen -> Token replaced on every list invalidation

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import json
import logging
from datetime import UTC, datetime
from typing import Any, Dict, Optional, Sequence, Tuple

from sqlalchemy import select
from sqlalchemy import update as sa_update

from models.domain.diagram_folders import DiagramFolder
from models.domain.diagrams import Diagram
from services.redis.cache._redis_diagram_cache_helpers import (
    CACHE_TTL,
    DIAGRAM_KEY,
    QUOTA_CHECK_ERROR,
    count_diagrams_from_db,
    diagram_spec_size_error,
)
from services.diagram.postgres_text import diagram_payload_needs_nul_strip, postgres_diagram_payload
from services.diagram.spec_coerce import coerce_diagram_spec
from services.redis.cache._redis_diagram_db import create_diagram_row, update_diagram_meta_row, update_diagram_row
from services.redis.cache._redis_diagram_list import (
    fill_list_cache,
    list_generation,
    list_key,
    load_diagram_list,
    paginate_diagram_list,
    queue_list_invalidation,
    read_cached_list,
)
from services.redis.cache.diagram_new_id import assign_id_for_new_diagram
from services.redis.cache.redis_cache_stampede import with_stampede_lock
from services.redis.redis_async_client import get_async_redis
from services.redis.redis_client import is_redis_available
from services.utils.error_types import DATABASE_ERRORS, REDIS_ERRORS
from services.utils.typing_helpers import result_rowcount
from utils.auth.school_tier import (
    format_diagram_save_limit_error,
    is_unlimited_diagram_limit,
    max_diagrams_for_user_id,
)
from utils.db.session_open import user_rls_session

logger = logging.getLogger(__name__)


class RedisDiagramCache:
    """
    Redis-based diagram caching with PostgreSQL persistence (write-through pattern).

    Pattern:
    - Write-through: Database first, then Redis cache (immediate durability)
    - Cache-aside: Redis for fast reads, database fallback for cache misses
    - Requires PostgreSQL: uses pg_insert with RETURNING and JSONB spec column
    """

    def __init__(self):
        """init  ."""
        logger.info(
            "[DiagramCache] Initialized: cache_ttl=%ss (tier-based diagram caps)",
            CACHE_TTL,
        )

    def _use_redis(self) -> bool:
        """Check if Redis is available."""
        return is_redis_available()

    def _get_diagram_key(self, user_id: int, diagram_id: str) -> str:
        """Get Redis key for a diagram."""
        return DIAGRAM_KEY.format(user_id=user_id, diagram_id=diagram_id)

    async def count_user_diagrams(
        self,
        user_id: int,
        organization_id: Optional[int] = None,
    ) -> Optional[int]:
        """
        Count user's non-deleted diagrams from PostgreSQL; None when unreadable.

        Quota enforcement needs an exact count, which no Redis key guarantees.
        """
        return await count_diagrams_from_db(user_id, organization_id)

    async def _resolve_diagram_cap(
        self,
        user_id: int,
        max_per_user: Optional[int],
        organization_id: Optional[int] = None,
    ) -> int:
        """Resolve diagram cap."""
        if max_per_user is not None:
            return int(max_per_user)
        async with user_rls_session(user_id, organization_id) as db:
            return await max_diagrams_for_user_id(db, user_id)

    async def save_diagram(
        self,
        user_id: int,
        diagram_id: Optional[str],
        title: str,
        diagram_type: str,
        spec: Dict[str, Any],
        language: str = "zh",
        thumbnail: Optional[str] = None,
        max_per_user: Optional[int] = None,
        organization_id: Optional[int] = None,
        source_channel: Optional[str] = None,
        conversation_id: Optional[str] = None,
        dify_user_key: Optional[str] = None,
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        Save diagram using write-through pattern: Database first, then Redis cache.

        Write-through pattern ensures immediate durability:
        1. Write to database (PostgreSQL)
        2. Then update Redis cache for fast reads

        Args:
            user_id: User ID
            diagram_id: Diagram UUID (None for new diagrams)
            title: Diagram title
            diagram_type: Type of diagram
            spec: Diagram specification
            language: Language code
            thumbnail: Base64 thumbnail

        Returns:
            Tuple of (success, diagram_id, error_message)
        """
        # Validate spec size — serialize once for the byte-length check only.
        # The same text tells us whether a null byte is present, so a clean
        # spec is not walked or copied.
        spec_json = json.dumps(spec)
        if diagram_payload_needs_nul_strip(title, spec_json, thumbnail):
            title, cleaned_spec, thumbnail = postgres_diagram_payload(title, spec, thumbnail)
            if cleaned_spec is not spec:
                spec = cleaned_spec
                spec_json = json.dumps(spec)
        size_error = diagram_spec_size_error(spec, spec_json)
        if size_error:
            return False, None, size_error
        # spec_json is not used further; SQLAlchemy handles JSONB serialization.

        is_new = diagram_id is None

        if is_new:
            diagram_cap = await self._resolve_diagram_cap(user_id, max_per_user, organization_id)
            current_count: Optional[int] = 0
            if not is_unlimited_diagram_limit(diagram_cap):
                current_count = await self.count_user_diagrams(user_id, organization_id)
            if current_count is None:
                return False, None, QUOTA_CHECK_ERROR
            diagram_id, quota_error = assign_id_for_new_diagram(diagram_cap, current_count)
            if quota_error:
                return False, None, quota_error
            if diagram_id is None:
                return False, None, "Failed to assign diagram id"

        now = datetime.now(UTC)

        # For updates, get existing data to preserve created_at and is_pinned
        existing_data = None
        if not is_new:
            existing_data = await self.get_diagram(user_id, diagram_id)
            if not existing_data:
                return False, None, "Diagram not found"

        # Write-through: Write to database FIRST.
        # Pass the dict directly — SQLAlchemy serialises JSONB columns automatically.
        if is_new:
            db_success, db_error = await create_diagram_row(
                user_id,
                diagram_id,
                title,
                diagram_type,
                spec,
                language,
                thumbnail,
                now,
                organization_id,
                source_channel=source_channel,
                conversation_id=conversation_id,
                dify_user_key=dify_user_key,
            )
        else:
            db_success, db_error = await update_diagram_row(
                diagram_id,
                user_id,
                title,
                spec,
                thumbnail,
                now,
                organization_id,
            )

        if not db_success:
            return False, diagram_id, db_error or "Failed to save diagram to database"

        # Build diagram data for Redis cache
        diagram_data = {
            "id": diagram_id,
            "user_id": user_id,
            "title": title,
            "diagram_type": diagram_type,
            "spec": spec,
            "language": language,
            "thumbnail": thumbnail,
            "created_at": existing_data["created_at"] if existing_data else now.isoformat(),
            "updated_at": now.isoformat(),
            "is_deleted": False,
            "is_pinned": existing_data.get("is_pinned", False) if existing_data else False,
            "folder_id": existing_data.get("folder_id") if existing_data else None,
            "knowledge_package_id": existing_data.get("knowledge_package_id") if existing_data else None,
        }

        # Then update Redis cache after the commit, in a single pipeline. Writers
        # overwrite unconditionally; cache-aside readers only fill a missing key
        # (JSON.SET NX), so a slow reader can never replace this newer blob.
        if self._use_redis():
            redis = get_async_redis()
            if redis:
                diagram_key = self._get_diagram_key(user_id, diagram_id)
                try:
                    async with redis.pipeline(transaction=False) as pipe:
                        # DELETE before JSON.SET to clear any stale key with wrong type.
                        pipe.delete(diagram_key)
                        pipe.json().set(diagram_key, "$", diagram_data)
                        pipe.expire(diagram_key, CACHE_TTL)
                        queue_list_invalidation(pipe, user_id)
                        await pipe.execute()

                    action = "Created" if is_new else "Updated"
                    logger.debug(
                        "[DiagramCache] %s diagram %s for user %s (write-through)",
                        action,
                        diagram_id,
                        user_id,
                    )
                except REDIS_ERRORS as e:
                    logger.warning(
                        "[DiagramCache] Redis cache update failed (diagram saved to database): %s",
                        e,
                    )
                    # Drop the key so the next GET falls through to Postgres
                    # instead of serving a stale pre-write blob.
                    try:
                        await redis.delete(diagram_key)
                    except REDIS_ERRORS as delete_exc:
                        logger.warning(
                            "[DiagramCache] Redis diagram key delete after cache write failure failed: %s",
                            delete_exc,
                        )

        return True, diagram_id, None

    async def update_diagram_meta_only(
        self,
        user_id: int,
        diagram_id: str,
        title: str,
        thumbnail: Optional[str],
    ) -> Tuple[bool, Optional[str]]:
        """
        Persist title/thumbnail without touching ``spec``.

        Safe for title-only PUTs and live workshops: avoids rewriting ``spec``
        from a possibly stale cache-aside blob.
        """
        existing = await self.get_diagram(user_id, diagram_id)
        if not existing:
            return False, "Diagram not found"
        if diagram_payload_needs_nul_strip(title, "", thumbnail):
            title, _, thumbnail = postgres_diagram_payload(title, {}, thumbnail)
        now = datetime.now(UTC)
        if not await update_diagram_meta_row(diagram_id, user_id, title, thumbnail, now):
            return False, "Failed to update diagram metadata"
        await self.invalidate_diagram(user_id, diagram_id)
        return True, None

    async def get_diagram(self, user_id: int, diagram_id: str) -> Optional[Dict[str, Any]]:
        """
        Get diagram from Redis cache, fallback to database if not cached (cache-aside pattern).

        Returns diagram data or None if not found.
        """
        # Try Redis first (cache-aside pattern)
        if self._use_redis():
            redis = get_async_redis()
            if redis:
                diagram_key = self._get_diagram_key(user_id, diagram_id)
                try:
                    # No TTL refresh on read: a stale blob must still age out.
                    json_result = await redis.json().get(diagram_key, "$")
                    if json_result:
                        diagram = json_result[0] if isinstance(json_result, list) else json_result
                        if isinstance(diagram, dict):
                            if not diagram.get("is_deleted", False):
                                return diagram
                            return None

                except REDIS_ERRORS as exc:
                    logger.warning("[DiagramCache] Redis get failed: %s", exc)
                    # Stale key with wrong type — remove it so the cache-aside
                    # write in _load_from_database can succeed with JSON type.
                    try:
                        await redis.delete(diagram_key)
                    except REDIS_ERRORS:
                        pass

        # Fallback to database (cache-aside pattern)
        return await self._load_from_database(user_id, diagram_id)

    async def _read_cached_diagram(self, user_id: int, diagram_id: str) -> Optional[Dict[str, Any]]:
        """Re-read cached diagram JSON without DB fallback (G6 loser path)."""
        if not self._use_redis():
            return None
        redis = get_async_redis()
        if redis is None:
            return None
        diagram_key = self._get_diagram_key(user_id, diagram_id)
        try:
            json_result = await redis.json().get(diagram_key, "$")
        except REDIS_ERRORS:
            return None
        if not json_result:
            return None
        diagram = json_result[0] if isinstance(json_result, list) else json_result
        if not isinstance(diagram, dict):
            return None
        if diagram.get("is_deleted", False):
            return None
        return diagram

    async def _query_diagram_from_db(self, user_id: int, diagram_id: str) -> Optional[Dict[str, Any]]:
        """Inner DB load — runs under the stampede lock when one was acquired."""
        try:
            async with user_rls_session(user_id) as db:
                result = await db.execute(
                    select(Diagram).where(
                        Diagram.id == diagram_id,
                        Diagram.user_id == user_id,
                        Diagram.is_deleted.is_(False),
                    )
                )
                diagram = result.scalar_one_or_none()

                if not diagram:
                    return None

                spec = coerce_diagram_spec(getattr(diagram, "spec", None))

                created_at_val = getattr(diagram, "created_at", None)
                updated_at_val = getattr(diagram, "updated_at", None)
                diagram_data = {
                    "id": getattr(diagram, "id", ""),
                    "user_id": getattr(diagram, "user_id", 0),
                    "title": getattr(diagram, "title", ""),
                    "diagram_type": getattr(diagram, "diagram_type", ""),
                    "spec": spec,
                    "language": getattr(diagram, "language", "zh"),
                    "thumbnail": getattr(diagram, "thumbnail", None),
                    "created_at": (created_at_val.isoformat() if created_at_val is not None else None),
                    "updated_at": (updated_at_val.isoformat() if updated_at_val is not None else None),
                    "is_deleted": getattr(diagram, "is_deleted", False),
                    "is_pinned": getattr(diagram, "is_pinned", False),
                    "folder_id": getattr(diagram, "folder_id", None),
                    "knowledge_package_id": getattr(diagram, "knowledge_package_id", None),
                }

            if self._use_redis():
                redis = get_async_redis()
                if redis:
                    try:
                        diagram_key = self._get_diagram_key(user_id, diagram_id)
                        # NX: a save that committed after our SELECT has already
                        # written a newer blob; never replace it with this one.
                        if await redis.json().set(diagram_key, "$", diagram_data, nx=True):
                            await redis.expire(diagram_key, CACHE_TTL)
                    except REDIS_ERRORS as exc:
                        logger.debug("[DiagramCache] Redis cache-aside write failed: %s", exc)

            return diagram_data
        except DATABASE_ERRORS as e:
            logger.error("[DiagramCache] Database load failed: %s", e)
            return None

    async def _load_from_database(self, user_id: int, diagram_id: str) -> Optional[Dict[str, Any]]:
        """Load diagram from database, protected against cache stampedes (G6)."""
        cache_key = self._get_diagram_key(user_id, diagram_id)

        async def _loader() -> Optional[Dict[str, Any]]:
            return await self._query_diagram_from_db(user_id, diagram_id)

        async def _reader() -> Optional[Dict[str, Any]]:
            return await self._read_cached_diagram(user_id, diagram_id)

        return await with_stampede_lock(cache_key, _loader, _reader)

    async def list_diagrams(
        self,
        user_id: int,
        page: int = 1,
        page_size: int = 10,
        max_per_user: Optional[int] = None,
        source_channel: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        List user's diagrams with pagination (cache-aside pattern).

        Checks Redis cache first. On cache miss, loads from database and caches in Redis.
        Pinned diagrams are sorted first, then by updated_at desc.
        ``source_channel`` loads tagged rows from the database (not the list cache).

        Returns:
            Dict with 'diagrams', 'total', 'page', 'page_size', 'has_more', 'max_diagrams'
        """
        diagram_cap = await self._resolve_diagram_cap(user_id, max_per_user)
        if source_channel:
            items = await load_diagram_list(user_id, source_channel=source_channel)
            return paginate_diagram_list(items, page, page_size, diagram_cap)

        if not self._use_redis():
            return paginate_diagram_list(await load_diagram_list(user_id), page, page_size, diagram_cap)
        redis = get_async_redis()
        items = await read_cached_list(redis, user_id)
        if items is None:
            generation = await list_generation(redis, user_id)
            items = await load_diagram_list(user_id)
            await fill_list_cache(redis, user_id, items, generation)
        return paginate_diagram_list(items, page, page_size, diagram_cap)

    async def delete_diagram(self, user_id: int, diagram_id: str) -> Tuple[bool, Optional[str]]:
        """
        Soft delete a diagram using write-through pattern: Database first, then Redis cache.

        Returns:
            Tuple of (success, error_message)
        """
        now = datetime.now(UTC)

        try:
            async with user_rls_session(user_id) as db:
                try:
                    result = await db.execute(
                        select(Diagram).where(Diagram.id == diagram_id, Diagram.user_id == user_id)
                    )
                    diagram = result.scalar_one_or_none()

                    if not diagram:
                        return False, "Diagram not found"

                    if getattr(diagram, "is_deleted", False):
                        return True, None

                    await db.execute(
                        sa_update(Diagram)
                        .where(Diagram.id == diagram_id, Diagram.user_id == user_id)
                        .values(is_deleted=True, updated_at=now)
                    )
                    await db.commit()
                except DATABASE_ERRORS as e:
                    await db.rollback()
                    logger.error("[DiagramCache] Database delete failed: %s", e)
                    return False, "Failed to delete diagram"
        except DATABASE_ERRORS as e:
            logger.error("[DiagramCache] Database connection failed: %s", e)
            return False, "Database error"

        await self.invalidate_diagram(user_id, diagram_id)
        logger.debug("[DiagramCache] Deleted diagram %s for user %s", diagram_id, user_id)
        return True, None

    async def duplicate_diagram(
        self,
        user_id: int,
        diagram_id: str,
        max_per_user: Optional[int] = None,
        organization_id: Optional[int] = None,
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        Duplicate an existing diagram.

        Returns:
            Tuple of (success, new_diagram_id, error_message)
        """
        diagram_cap = await self._resolve_diagram_cap(user_id, max_per_user, organization_id)
        if not is_unlimited_diagram_limit(diagram_cap):
            current_count = await self.count_user_diagrams(user_id, organization_id)
            if current_count is None:
                return False, None, QUOTA_CHECK_ERROR
            if current_count >= diagram_cap:
                return False, None, format_diagram_save_limit_error(diagram_cap)

        # Get original diagram
        original = await self.get_diagram(user_id, diagram_id)
        if not original:
            return False, None, "Original diagram not found"

        # Create copy with new title
        new_title = f"{original['title']} (Copy)"
        if len(new_title) > 200:
            new_title = new_title[:197] + "..."

        success, new_id, error = await self.save_diagram(
            user_id=user_id,
            diagram_id=None,  # Create new
            title=new_title,
            diagram_type=original["diagram_type"],
            spec=original["spec"],
            language=original.get("language", "zh"),
            thumbnail=original.get("thumbnail"),
            max_per_user=diagram_cap,
            organization_id=organization_id,
        )

        return success, new_id, error

    async def pin_diagram(self, user_id: int, diagram_id: str, pinned: bool) -> Tuple[bool, Optional[str]]:
        """
        Pin or unpin a diagram using write-through pattern: Database first, then Redis cache.

        Args:
            user_id: User ID
            diagram_id: Diagram ID
            pinned: True to pin, False to unpin

        Returns:
            Tuple of (success, error_message)
        """
        now = datetime.now(UTC)

        try:
            async with user_rls_session(user_id) as db:
                try:
                    stmt = (
                        sa_update(Diagram)
                        .where(
                            Diagram.id == diagram_id,
                            Diagram.user_id == user_id,
                            Diagram.is_deleted.is_(False),
                        )
                        .values(is_pinned=pinned, updated_at=now)
                    )
                    result = await db.execute(stmt)
                    if result_rowcount(result) == 0:
                        return False, "Diagram not found"
                    await db.commit()
                except DATABASE_ERRORS as e:
                    await db.rollback()
                    logger.error("[DiagramCache] Database pin failed: %s", e)
                    return False, "Failed to update diagram"
        except DATABASE_ERRORS as e:
            logger.error("[DiagramCache] Pin connection failed: %s", e)
            return False, "Database error"

        await self.invalidate_diagram(user_id, diagram_id)
        return True, None

    async def move_diagram_to_folder(
        self,
        user_id: int,
        diagram_id: str,
        folder_id: Optional[str],
        organization_id: Optional[int] = None,
    ) -> Tuple[bool, Optional[str]]:
        """Assign a diagram to an archive folder, or clear folder_id when None."""
        now = datetime.now(UTC)

        try:
            async with user_rls_session(user_id, organization_id) as db:
                try:
                    if folder_id is not None:
                        folder_result = await db.execute(
                            select(DiagramFolder.id).where(
                                DiagramFolder.id == folder_id,
                                DiagramFolder.user_id == user_id,
                            )
                        )
                        if folder_result.scalar_one_or_none() is None:
                            return False, "Folder not found"

                    stmt = (
                        sa_update(Diagram)
                        .where(
                            Diagram.id == diagram_id,
                            Diagram.user_id == user_id,
                            Diagram.is_deleted.is_(False),
                        )
                        .values(folder_id=folder_id, updated_at=now)
                    )
                    result = await db.execute(stmt)
                    if result_rowcount(result) == 0:
                        return False, "Diagram not found"
                    await db.commit()
                except DATABASE_ERRORS as exc:
                    await db.rollback()
                    logger.error("[DiagramCache] move to folder DB failed: %s", exc)
                    return False, "Failed to move diagram"
        except DATABASE_ERRORS as exc:
            logger.error("[DiagramCache] move to folder connection failed: %s", exc)
            return False, "Database error"

        await self.invalidate_diagram(user_id, diagram_id)
        return True, None

    async def delete_diagram_folder(
        self,
        user_id: int,
        folder_id: str,
    ) -> Tuple[bool, Optional[str]]:
        """Delete folder; diagrams.folder_id is cleared via ON DELETE SET NULL."""
        try:
            async with user_rls_session(user_id) as db:
                try:
                    result = await db.execute(
                        select(DiagramFolder).where(
                            DiagramFolder.id == folder_id,
                            DiagramFolder.user_id == user_id,
                        )
                    )
                    folder = result.scalar_one_or_none()
                    if not folder:
                        return False, "Folder not found"
                    filed = await db.execute(
                        select(Diagram.id).where(Diagram.folder_id == folder_id, Diagram.user_id == user_id)
                    )
                    filed_ids = [str(diagram_id) for diagram_id in filed.scalars().all()]
                    await db.delete(folder)
                    await db.commit()
                except DATABASE_ERRORS as exc:
                    await db.rollback()
                    logger.error("[DiagramCache] delete folder DB failed: %s", exc)
                    return False, "Failed to delete folder"
        except DATABASE_ERRORS as exc:
            logger.error("[DiagramCache] delete folder connection failed: %s", exc)
            return False, "Database error"

        # ON DELETE SET NULL cleared folder_id on these rows; their cached blobs still carry it.
        await self.invalidate_diagrams(user_id, filed_ids)
        return True, None

    async def preload_user_diagrams(self, user_id: int) -> bool:
        """Warm the user's library list in Redis after login (fire-and-forget).

        Returns True when the list is cached afterwards (or already was).
        """
        if not self._use_redis():
            return False
        redis = get_async_redis()
        try:
            if await redis.exists(list_key(user_id)):
                return True
        except REDIS_ERRORS as exc:
            logger.warning("[DiagramCache] Preload failed for user %s: %s", user_id, exc)
            return False
        generation = await list_generation(redis, user_id)
        items = await load_diagram_list(user_id)
        return await fill_list_cache(redis, user_id, items, generation)

    async def invalidate_user_list(self, user_id: int) -> None:
        """Drop the cached diagram list for a user (e.g. after workshop start/stop)."""
        await self.invalidate_diagrams(user_id, [])

    async def invalidate_diagram(self, user_id: int, diagram_id: str) -> None:
        """Drop one cached diagram and the user's list (e.g. after collab flush)."""
        await self.invalidate_diagrams(user_id, [diagram_id])

    async def invalidate_diagrams(self, user_id: int, diagram_ids: Sequence[str]) -> None:
        """Drop cached diagrams and the user's list in one round trip."""
        if not self._use_redis():
            return
        redis = get_async_redis()
        try:
            async with redis.pipeline(transaction=False) as pipe:
                for diagram_id in diagram_ids:
                    pipe.delete(self._get_diagram_key(user_id, diagram_id))
                queue_list_invalidation(pipe, user_id)
                await pipe.execute()
        except REDIS_ERRORS as exc:
            logger.warning(
                "[DiagramCache] invalidate failed user=%s diagrams=%s: %s",
                user_id,
                diagram_ids,
                exc,
            )


class _DiagramCacheState:
    """Holds the global RedisDiagramCache singleton."""

    cache_instance: RedisDiagramCache | None = None


_diagram_cache_state = _DiagramCacheState()


def get_diagram_cache() -> RedisDiagramCache:
    """Get or create global diagram cache instance."""
    if _diagram_cache_state.cache_instance is None:
        _diagram_cache_state.cache_instance = RedisDiagramCache()
    return _diagram_cache_state.cache_instance
