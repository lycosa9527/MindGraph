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

from redis.exceptions import ResponseError
from sqlalchemy import delete, select
from sqlalchemy import update as sa_update

from models.domain.diagram_folders import DiagramFolder
from models.domain.diagrams import Diagram
from services.diagram.postgres_text import diagram_payload_needs_nul_strip, postgres_diagram_payload
from services.redis.cache._redis_diagram_cache_helpers import (
    CACHE_TTL,
    DIAGRAM_KEY,
    QUOTA_CHECK_ERROR,
    diagram_spec_size_error,
)
from services.diagram_shares.access import grantee_user_ids
from services.redis.cache._redis_diagram_db import (
    create_diagram_row,
    load_diagram_row,
    update_diagram_meta_row,
    update_diagram_row,
)
from services.redis.cache._redis_diagram_list import (
    cache_generation,
    fill_detail_cache,
    fill_list_cache,
    invalidate_cache,
    list_key,
    load_diagram_list,
    load_diagram_list_result,
    paginate_diagram_list,
    read_cached_list,
)
from services.redis.cache.redis_cache_stampede import with_stampede_lock
from services.redis.redis_async_client import get_async_redis
from services.redis.redis_client import is_redis_available
from services.utils.error_types import DATABASE_ERRORS, REDIS_ERRORS
from services.utils.typing_helpers import result_rowcount
from utils.auth.school_tier import max_diagrams_for_user_id
from utils.db.session_open import user_rls_session

logger = logging.getLogger(__name__)


class DiagramLibraryUnavailable(Exception):
    """The library list could not be loaded from Redis or PostgreSQL."""


class RedisDiagramCache:
    """
    Redis-based diagram caching with PostgreSQL persistence (write-through pattern).

    Pattern:
    - Write-through: Database first, then Redis cache (immediate durability)
    - Cache-aside: Redis for fast reads, database fallback for cache misses
    - Requires PostgreSQL: uses pg_insert with RETURNING and JSONB spec column
    """

    def __init__(self):
        """Log the configured expiry without connecting to Redis."""
        logger.info(
            "[DiagramCache] Initialized: cache_ttl=%ss (tier-based diagram caps)",
            CACHE_TTL,
        )

    def _redis_client(self) -> Any:
        """A missing or misconfigured cache must not block a database write."""
        if not is_redis_available():
            return None
        try:
            return get_async_redis()
        except REDIS_ERRORS as exc:
            logger.warning("[DiagramCache] Redis client unavailable: %s", exc)
            return None

    def _get_diagram_key(self, user_id: int, diagram_id: str) -> str:
        """Get Redis key for a diagram."""
        return DIAGRAM_KEY.format(user_id=user_id, diagram_id=diagram_id)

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

        redis = self._redis_client()
        generation = await cache_generation(redis, user_id) if redis is not None else None
        now = datetime.now(UTC)
        if diagram_id is None:
            try:
                diagram_cap = await self._resolve_diagram_cap(user_id, max_per_user, organization_id)
            except DATABASE_ERRORS as exc:
                logger.error("[DiagramCache] Diagram cap lookup failed: %s", exc)
                return False, None, QUOTA_CHECK_ERROR
            diagram_data, db_error = await create_diagram_row(
                user_id,
                diagram_cap,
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
            diagram_data, db_error = await update_diagram_row(
                diagram_id,
                user_id,
                title,
                spec,
                thumbnail,
                now,
                organization_id,
            )

        if diagram_data is None:
            return False, diagram_id, db_error or "Failed to save diagram to database"

        diagram_id = str(diagram_data["id"])
        if redis is None:
            return True, diagram_id, None
        if generation is not None:
            try:
                key = self._get_diagram_key(user_id, diagram_id)
                await fill_detail_cache(redis, user_id, key, diagram_data, generation, committed=True)
                return True, diagram_id, None
            except REDIS_ERRORS as exc:
                logger.warning("[DiagramCache] Redis write failed after database commit: %s", exc)
        await invalidate_cache(redis, user_id, [self._get_diagram_key(user_id, diagram_id)])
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
        if diagram_payload_needs_nul_strip(title, "", thumbnail):
            title, _, thumbnail = postgres_diagram_payload(title, {}, thumbnail)
        now = datetime.now(UTC)
        updated, error = await update_diagram_meta_row(diagram_id, user_id, title, thumbnail, now)
        if not updated:
            return False, error
        await self.invalidate_diagram(user_id, diagram_id)
        return True, None

    async def get_diagram(self, user_id: int, diagram_id: str) -> Optional[Dict[str, Any]]:
        """
        Get diagram from Redis cache, fallback to database if not cached (cache-aside pattern).

        Returns diagram data or None if not found.
        """
        redis = self._redis_client()
        diagram_key = self._get_diagram_key(user_id, diagram_id)

        async def load() -> Optional[Dict[str, Any]]:
            generation = await cache_generation(redis, user_id) if redis is not None else None
            try:
                data = await load_diagram_row(user_id, diagram_id)
            except DATABASE_ERRORS as exc:
                logger.error("[DiagramCache] Database load failed: %s", exc)
                return None
            if data is not None and generation is not None:
                try:
                    await fill_detail_cache(redis, user_id, diagram_key, data, generation)
                except REDIS_ERRORS as exc:
                    logger.debug("[DiagramCache] Redis cache-aside write failed: %s", exc)
            return data

        if redis is None:
            return await load()

        async def read() -> Optional[Dict[str, Any]]:
            try:
                result = await redis.json().get(diagram_key, "$")
                if not result:
                    return None
                diagram = result[0] if isinstance(result, list) else result
                if (
                    isinstance(diagram, dict)
                    and diagram.get("id") == diagram_id
                    and diagram.get("user_id") == user_id
                    and not diagram.get("is_deleted")
                    and isinstance(diagram.get("spec"), dict)
                    and {"title", "diagram_type"}.issubset(diagram)
                ):
                    return diagram
            except REDIS_ERRORS as exc:
                logger.warning("[DiagramCache] Redis get failed: %s", exc)
                if not isinstance(exc, ResponseError) or "WRONGTYPE" not in str(exc):
                    return None
            # Invalid payload or an older key with the wrong Redis type.
            try:
                await redis.delete(diagram_key)
            except REDIS_ERRORS as exc:
                logger.debug("[DiagramCache] Dropping invalid detail failed: %s", exc)
            return None

        cached = await read()
        if cached is not None:
            return cached
        return await with_stampede_lock(diagram_key, load, read)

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
            if items is None:
                raise DiagramLibraryUnavailable()
            return paginate_diagram_list(items, page, page_size, diagram_cap)

        redis = self._redis_client()
        if redis is None:
            items = await load_diagram_list(user_id)
            if items is None:
                raise DiagramLibraryUnavailable()
            return paginate_diagram_list(items, page, page_size, diagram_cap)
        items = await read_cached_list(redis, user_id)
        if items is None:
            items = await self._load_library(redis, user_id)
        if items is None:
            raise DiagramLibraryUnavailable()
        return paginate_diagram_list(items, page, page_size, diagram_cap)

    async def _load_library(self, redis: Any, user_id: int) -> Optional[list[Dict[str, Any]]]:
        """Share the cache miss between login preload and concurrent library requests."""

        async def load() -> Optional[list[Dict[str, Any]]]:
            generation = await cache_generation(redis, user_id)
            items, cacheable = await load_diagram_list_result(user_id)
            if items is not None and cacheable:
                await fill_list_cache(redis, user_id, items, generation)
            return items

        async def read() -> Optional[list[Dict[str, Any]]]:
            return await read_cached_list(redis, user_id)

        return await with_stampede_lock(list_key(user_id), load, read)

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
                    owned = (Diagram.id == diagram_id, Diagram.user_id == user_id)
                    result = await db.execute(
                        sa_update(Diagram)
                        .where(*owned, Diagram.is_deleted.is_(False))
                        .values(is_deleted=True, updated_at=now)
                    )
                    if result_rowcount(result) == 0:
                        # A retry after a failed invalidation must drop stale cache entries too.
                        found = await db.execute(select(Diagram.id).where(*owned))
                        if found.scalar_one_or_none() is None:
                            return False, "Diagram not found"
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
        language: Optional[str] = None,
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        Duplicate an existing diagram into the same archive folder.

        Returns:
            Tuple of (success, new_diagram_id, error_message)
        """
        original = await self.get_diagram(user_id, diagram_id)
        if not original:
            return False, None, "Original diagram not found"

        new_title = duplicated_diagram_title(str(original["title"]), language)
        saved, new_id, save_error = await self.save_diagram(
            user_id=user_id,
            diagram_id=None,
            title=new_title,
            diagram_type=original["diagram_type"],
            spec=original["spec"],
            language=original.get("language", "zh"),
            thumbnail=original.get("thumbnail"),
            max_per_user=max_per_user,
            organization_id=organization_id,
        )
        if not saved or not new_id:
            return saved, new_id, save_error

        folder_id = original.get("folder_id")
        if isinstance(folder_id, str) and folder_id:
            moved, move_error = await self.move_diagram_to_folder(
                user_id,
                new_id,
                folder_id,
                organization_id,
            )
            if not moved:
                logger.warning(
                    "[DiagramCache] Duplicated diagram %s but folder copy failed: %s",
                    new_id,
                    move_error,
                )
        elif original.get("library_saved_at"):
            _saved_at, library_error = await self.save_diagram_to_library(user_id, new_id)
            if library_error:
                logger.warning(
                    "[DiagramCache] Duplicated diagram %s but library copy failed: %s",
                    new_id,
                    library_error,
                )
        return True, new_id, None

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
                        .values(is_pinned=pinned)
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

    async def save_diagram_to_library(self, user_id: int, diagram_id: str) -> Tuple[Optional[str], Optional[str]]:
        """Mark a diagram as kept in My library. Idempotent when already saved."""
        saved_at = datetime.now(UTC)
        try:
            async with user_rls_session(user_id) as db:
                try:
                    current = (
                        await db.execute(
                            select(Diagram.library_saved_at).where(
                                Diagram.id == diagram_id,
                                Diagram.user_id == user_id,
                                Diagram.is_deleted.is_(False),
                            )
                        )
                    ).scalar_one_or_none()
                    if current is None:
                        stmt = (
                            sa_update(Diagram)
                            .where(
                                Diagram.id == diagram_id,
                                Diagram.user_id == user_id,
                                Diagram.is_deleted.is_(False),
                            )
                            .values(library_saved_at=saved_at)
                        )
                        result = await db.execute(stmt)
                        if result_rowcount(result) == 0:
                            return None, "Diagram not found"
                        await db.commit()
                    else:
                        saved_at = current if current.tzinfo is not None else current.replace(tzinfo=UTC)
                except DATABASE_ERRORS as exc:
                    await db.rollback()
                    logger.error("[DiagramCache] Database library save failed: %s", exc)
                    return None, "Failed to save diagram to library"
        except DATABASE_ERRORS as exc:
            logger.error("[DiagramCache] Library save connection failed: %s", exc)
            return None, "Database error"

        await self.invalidate_diagram(user_id, diagram_id)
        return saved_at.isoformat(), None

    async def remove_diagram_from_library(self, user_id: int, diagram_id: str) -> Tuple[bool, Optional[str]]:
        """Drop My library membership. The saved diagram stays in recent records."""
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
                        .values(library_saved_at=None, folder_id=None)
                    )
                    result = await db.execute(stmt)
                    if result_rowcount(result) == 0:
                        return False, "Diagram not found"
                    await db.commit()
                except DATABASE_ERRORS as exc:
                    await db.rollback()
                    logger.error("[DiagramCache] Database library remove failed: %s", exc)
                    return False, "Failed to remove diagram from library"
        except DATABASE_ERRORS as exc:
            logger.error("[DiagramCache] Library remove connection failed: %s", exc)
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
                        .values(
                            folder_id=folder_id,
                            library_saved_at=(datetime.now(UTC) if folder_id is not None else Diagram.library_saved_at),
                        )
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
                    # Block new FK references until the set of keys to invalidate is final.
                    owned = (DiagramFolder.id == folder_id, DiagramFolder.user_id == user_id)
                    result = await db.execute(select(DiagramFolder.id).where(*owned).with_for_update())
                    if result.scalar_one_or_none() is None:
                        return False, "Folder not found"
                    filed = await db.execute(
                        select(Diagram.id).where(Diagram.folder_id == folder_id, Diagram.user_id == user_id)
                    )
                    filed_ids = [str(diagram_id) for diagram_id in filed.scalars().all()]
                    await db.execute(delete(DiagramFolder).where(*owned))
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
        redis = self._redis_client()
        if redis is None:
            return False
        try:
            if await redis.exists(list_key(user_id)):
                return True
            items = await self._load_library(redis, user_id)
            return items is not None and bool(await redis.exists(list_key(user_id)))
        except REDIS_ERRORS as exc:
            logger.warning("[DiagramCache] Preload failed for user %s: %s", user_id, exc)
            return False

    async def invalidate_user_list(self, user_id: int) -> None:
        """Drop the cached diagram list for a user (e.g. after workshop start/stop)."""
        await self.invalidate_diagrams(user_id, [])

    async def invalidate_diagram(self, user_id: int, diagram_id: str) -> None:
        """Drop one cached diagram and the user's list (e.g. after collab flush)."""
        await self.invalidate_diagrams(user_id, [diagram_id])

    async def invalidate_diagram_for_owner_and_grantees(self, owner_id: int, diagram_id: str) -> None:
        """Drop the owner cache and every recipient library list for this diagram."""
        await self.invalidate_diagram(owner_id, diagram_id)
        for grantee_id in await grantee_user_ids(owner_id, diagram_id):
            await self.invalidate_user_list(grantee_id)

    async def invalidate_diagrams(self, user_id: int, diagram_ids: Sequence[str]) -> None:
        """Drop cached diagrams and the user's list in one round trip."""
        redis = self._redis_client()
        if redis is None:
            return
        keys = [self._get_diagram_key(user_id, diagram_id) for diagram_id in diagram_ids]
        await invalidate_cache(redis, user_id, keys)


def duplicated_diagram_title(title: str, language: Optional[str] = None) -> str:
    """Return a copy title that stays within the 200-character column."""
    suffix = " 副本" if language in ("zh", "zh-tw") else " (Copy)"
    combined = f"{title}{suffix}"
    if len(combined) <= 200:
        return combined
    return combined[:197] + "..."


class _DiagramCacheState:
    """Holds the global RedisDiagramCache singleton."""

    cache_instance: RedisDiagramCache | None = None


_diagram_cache_state = _DiagramCacheState()


def get_diagram_cache() -> RedisDiagramCache:
    """Get or create global diagram cache instance."""
    if _diagram_cache_state.cache_instance is None:
        _diagram_cache_state.cache_instance = RedisDiagramCache()
    return _diagram_cache_state.cache_instance
