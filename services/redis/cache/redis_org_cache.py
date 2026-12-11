"""
Redis Organization Cache Service
================================

High-performance organization caching using Redis with write-through pattern.
Database remains source of truth, Redis provides fast read cache.

Features:
- O(1) organization lookups by ID, code, or invitation code
- Automatic database fallback on cache miss
- Write-through pattern (database first, then Redis)
- Non-blocking cache operations
- Comprehensive error handling

Key Schema:
- org:{id} -> Hash with org data
- org:code:{code} -> String pointing to org ID (index)
- org:invite:{invite_code} -> String pointing to org ID (index)

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Dict, List, Optional, cast

from sqlalchemy import select

from models.domain.auth import Organization
from services.redis.cache.redis_cache_stampede import with_stampede_lock
from services.redis.cache.redis_hash_fill import fill_hash_if_absent
from services.redis import keys as _keys
from services.redis.redis_async_client import get_async_redis
from services.redis.redis_client import is_redis_available
from services.utils.error_types import REDIS_ERRORS
from services.utils.typing_helpers import redis_hash_to_str
from utils.auth.school_tier_defs import EXTRA_MEMBER_SEATS_MAX
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)
ORG_CACHE_TTL = _keys.TTL_ORG
# Hashes written before this field existed must miss and reload, or @-mentions
# keep a blank alias until the 24h TTL expires.
_ORG_HASH_SCHEMA_FIELD = "show_chain_of_thought_oto"
# Bumped when expires_at moved to UTC digits, so a hash from the old clock reloads.
_ORG_EXPIRES_CLOCK_FIELD = "expires_clock"


class OrganizationCache:
    """
    Redis-based organization caching service.

    Provides fast organization lookups with automatic database fallback.
    Uses write-through pattern: database is source of truth, Redis is cache.
    """

    def __init__(self):
        """Initialize OrganizationCache instance."""

    def _serialize_org(self, org: Organization) -> Dict[str, str]:
        """
        Serialize Organization object to dict for Redis hash storage.

        Args:
            org: Organization SQLAlchemy model instance

        Returns:
            Dict with string values for Redis hash
        """
        created_at_val = getattr(org, "created_at", None)
        expires_at_val = getattr(org, "expires_at", None)
        is_active_val = getattr(org, "is_active", True) if hasattr(org, "is_active") else True
        return {
            "id": str(getattr(org, "id", 0)),
            "code": str(getattr(org, "code", None) or ""),
            "name": str(getattr(org, "name", None) or ""),
            "display_name": str(getattr(org, "display_name", None) or ""),
            "mindmate_agent_name": str(getattr(org, "mindmate_agent_name", None) or ""),
            "mindmate_agent_alias": str(getattr(org, "mindmate_agent_alias", None) or ""),
            "mindmate_agent_avatar_url": str(getattr(org, "mindmate_agent_avatar_url", None) or ""),
            "invitation_code": str(getattr(org, "invitation_code", None) or ""),
            "created_at": created_at_val.isoformat() if created_at_val else "",
            "expires_at": expires_at_val.isoformat() if expires_at_val else "",
            _ORG_EXPIRES_CLOCK_FIELD: "utc",
            "is_active": "1" if is_active_val else "0",
            "school_tier": str(getattr(org, "school_tier", None) or "trial"),
            "extra_member_seats": str(int(getattr(org, "extra_member_seats", 0) or 0)),
            "teaching_design_template_key": str(getattr(org, "teaching_design_template_key", None) or ""),
            "show_chain_of_thought_oto": "1" if getattr(org, "show_chain_of_thought_oto", False) else "0",
            "show_chain_of_thought_internal_group": (
                "1" if getattr(org, "show_chain_of_thought_internal_group", False) else "0"
            ),
            "show_chain_of_thought_cross_org_group": (
                "1" if getattr(org, "show_chain_of_thought_cross_org_group", False) else "0"
            ),
        }

    def _hash_schema_current(self, data: Mapping[Any, Any]) -> bool:
        """False when a cached hash predates the current org fields."""
        normalized = redis_hash_to_str(data)
        return _ORG_HASH_SCHEMA_FIELD in normalized and _ORG_EXPIRES_CLOCK_FIELD in normalized

    def _deserialize_org(self, data: dict[bytes | str, bytes | str]) -> Organization:
        """
        Deserialize dict from Redis hash to Organization object.

        Args:
            data: Dict from Redis hash_get_all()

        Returns:
            Organization SQLAlchemy model instance (detached from session)
        """
        normalized = redis_hash_to_str(data)
        org = Organization()
        setattr(org, "id", int(normalized.get("id", "0")))
        setattr(org, "code", normalized.get("code") or None)
        setattr(org, "name", normalized.get("name") or None)
        setattr(org, "invitation_code", normalized.get("invitation_code") or None)
        display_name_val = normalized.get("display_name") or None
        if hasattr(Organization, "display_name"):
            setattr(org, "display_name", display_name_val)
        if hasattr(Organization, "mindmate_agent_name"):
            setattr(org, "mindmate_agent_name", normalized.get("mindmate_agent_name") or None)
        if hasattr(Organization, "mindmate_agent_alias"):
            setattr(org, "mindmate_agent_alias", normalized.get("mindmate_agent_alias") or None)
        if hasattr(Organization, "mindmate_agent_avatar_url"):
            setattr(org, "mindmate_agent_avatar_url", normalized.get("mindmate_agent_avatar_url") or None)

        # Parse datetime fields
        if normalized.get("created_at"):
            try:
                setattr(org, "created_at", datetime.fromisoformat(normalized["created_at"]))
            except (ValueError, TypeError):
                setattr(org, "created_at", datetime.now(UTC))
        else:
            setattr(org, "created_at", datetime.now(UTC))

        if normalized.get("expires_at"):
            try:
                setattr(org, "expires_at", datetime.fromisoformat(normalized["expires_at"]))
            except (ValueError, TypeError):
                setattr(org, "expires_at", None)
        else:
            setattr(org, "expires_at", None)

        # Parse boolean
        if hasattr(Organization, "is_active"):
            setattr(org, "is_active", normalized.get("is_active", "0") == "1")

        if hasattr(Organization, "school_tier"):
            setattr(org, "school_tier", normalized.get("school_tier") or "trial")

        if hasattr(Organization, "extra_member_seats"):
            try:
                extra_seats = int(normalized.get("extra_member_seats") or "0")
            except (TypeError, ValueError):
                extra_seats = 0
            setattr(
                org,
                "extra_member_seats",
                max(0, min(extra_seats, EXTRA_MEMBER_SEATS_MAX)),
            )

        if hasattr(Organization, "teaching_design_template_key"):
            setattr(
                org,
                "teaching_design_template_key",
                normalized.get("teaching_design_template_key") or None,
            )

        for flag_name in (
            "show_chain_of_thought_oto",
            "show_chain_of_thought_internal_group",
            "show_chain_of_thought_cross_org_group",
        ):
            if hasattr(Organization, flag_name):
                setattr(org, flag_name, normalized.get(flag_name) == "1")

        return org

    async def _read_cached_by_id(self, org_id: int) -> Optional[Organization]:
        """Re-read cached org hash by ID without DB fallback (G6 loser path)."""
        redis = get_async_redis()
        if redis is None:
            return None
        try:
            cached = await redis.hgetall(_keys.ORG_BY_ID.format(org_id=org_id))
        except REDIS_ERRORS:
            return None
        if not cached or not self._hash_schema_current(cached):
            return None
        try:
            return self._deserialize_org(cached)
        except REDIS_ERRORS:
            return None

    async def _read_cached_by_code(self, code: str) -> Optional[Organization]:
        """Re-read cached org via code index (G6 loser path)."""
        redis = get_async_redis()
        if redis is None:
            return None
        try:
            org_id_str = await redis.get(_keys.ORG_BY_CODE.format(code=code))
        except REDIS_ERRORS:
            return None
        if not org_id_str:
            return None
        try:
            return await self._read_cached_by_id(int(org_id_str))
        except (ValueError, TypeError):
            return None

    async def _read_cached_by_invite(self, invite_code: str) -> Optional[Organization]:
        """Re-read cached org via invitation index (G6 loser path)."""
        redis = get_async_redis()
        if redis is None:
            return None
        try:
            org_id_str = await redis.get(_keys.ORG_BY_INVITE.format(invite_code=invite_code))
        except REDIS_ERRORS:
            return None
        if not org_id_str:
            return None
        try:
            return await self._read_cached_by_id(int(org_id_str))
        except (ValueError, TypeError):
            return None

    async def _query_database(
        self,
        org_id: Optional[int] = None,
        code: Optional[str] = None,
        invite_code: Optional[str] = None,
    ) -> Optional[Organization]:
        """Inner DB load — runs under the stampede lock when one was acquired.

        The Redis write happens after the session closes. ``cache_org`` waits
        on the Redis connect timeout when Redis is down, and holding the
        transaction open across that wait trips
        ``idle_in_transaction_session_timeout``.
        """
        org: Optional[Organization] = None
        async with system_rls_session() as db:
            if org_id:
                result = await db.execute(select(Organization).where(Organization.id == org_id))
                org = result.scalar_one_or_none()
            elif code:
                result = await db.execute(select(Organization).where(Organization.code == code))
                org = result.scalar_one_or_none()
            elif invite_code:
                result = await db.execute(select(Organization).where(Organization.invitation_code == invite_code))
                org = result.scalar_one_or_none()
            else:
                return None

        if org is not None:
            await self._cache_org_if_absent(org)
        return org

    async def _cache_org_if_absent(self, org: Organization) -> bool:
        """Cache-aside fill after a DB read: never replaces a hash a writer stored."""
        if not is_redis_available():
            return False
        redis_client = get_async_redis()
        if not redis_client:
            return False
        org_id = int(getattr(org, "id", 0))
        index_keys = []
        org_code = getattr(org, "code", None)
        if org_code:
            index_keys.append(_keys.ORG_BY_CODE.format(code=org_code))
        org_invite = getattr(org, "invitation_code", None)
        if org_invite:
            index_keys.append(_keys.ORG_BY_INVITE.format(invite_code=org_invite))
        try:
            return await fill_hash_if_absent(
                redis_client,
                _keys.ORG_BY_ID.format(org_id=org_id),
                self._serialize_org(org),
                index_keys,
                str(org_id),
                ORG_CACHE_TTL,
            )
        except REDIS_ERRORS as exc:
            logger.warning("[OrgCache] Cache-aside fill failed for org ID %s: %s", org_id, exc)
            return False

    async def _load_from_database(
        self,
        org_id: Optional[int] = None,
        code: Optional[str] = None,
        invite_code: Optional[str] = None,
    ) -> Optional[Organization]:
        """
        Load organization from database, protected against cache stampedes (G6).

        Args:
            org_id: Organization ID to load (if provided)
            code: Organization code to load (if provided)
            invite_code: Invitation code to load (if provided)

        Returns:
            Organization object or None if not found
        """
        if org_id:
            cache_key = _keys.ORG_BY_ID.format(org_id=org_id)

            async def _reader() -> Optional[Organization]:
                return await self._read_cached_by_id(org_id)

        elif code:
            cache_key = _keys.ORG_BY_CODE.format(code=code)

            async def _reader() -> Optional[Organization]:
                return await self._read_cached_by_code(code)

        elif invite_code:
            cache_key = _keys.ORG_BY_INVITE.format(invite_code=invite_code)

            async def _reader() -> Optional[Organization]:
                return await self._read_cached_by_invite(invite_code)

        else:
            return None

        async def _loader() -> Optional[Organization]:
            return await self._query_database(org_id=org_id, code=code, invite_code=invite_code)

        return await with_stampede_lock(cache_key, _loader, _reader)

    async def get_by_id(self, org_id: int) -> Optional[Organization]:
        """
        Get organization by ID with cache lookup and database fallback.

        Args:
            org_id: Organization ID

        Returns:
            Organization object or None if not found
        """
        if not is_redis_available():
            logger.debug("[OrgCache] Redis unavailable, loading org ID %s from database", org_id)
            return await self._load_from_database(org_id=org_id)

        redis = get_async_redis()
        if not redis:
            return await self._load_from_database(org_id=org_id)

        try:
            key = _keys.ORG_BY_ID.format(org_id=org_id)
            cached = await redis.hgetall(key)

            if cached and not self._hash_schema_current(cached):
                logger.debug(
                    "[OrgCache] Stale org hash for ID %s, reloading from database",
                    org_id,
                )
                await redis.delete(key)
                return await self._load_from_database(org_id=org_id)

            if cached:
                try:
                    org = self._deserialize_org(cached)
                    return org
                except (KeyError, ValueError, TypeError) as e:
                    logger.error(
                        "[OrgCache] Corrupted cache for org ID %s: %s",
                        org_id,
                        e,
                        exc_info=True,
                    )
                    try:
                        await redis.delete(key)
                    except REDIS_ERRORS as exc:
                        logger.debug(
                            "Corrupted org cache entry deletion failed for org ID %s: %s",
                            org_id,
                            exc,
                        )
                    return await self._load_from_database(org_id=org_id)
        except REDIS_ERRORS as exc:
            logger.warning(
                "[OrgCache] Redis error for org ID %s, falling back to database: %s",
                org_id,
                exc,
            )
            return await self._load_from_database(org_id=org_id)

        logger.debug("[OrgCache] Cache miss for org ID %s, loading from database", org_id)
        return await self._load_from_database(org_id=org_id)

    async def get_by_code(self, code: str) -> Optional[Organization]:
        """
        Get organization by code with cache lookup and database fallback.

        Args:
            code: Organization code

        Returns:
            Organization object or None if not found
        """
        if not is_redis_available():
            logger.debug(
                "[OrgCache] Redis unavailable, loading org by code %s from database",
                code,
            )
            return await self._load_from_database(code=code)

        redis = get_async_redis()
        if not redis:
            return await self._load_from_database(code=code)

        try:
            index_key = _keys.ORG_BY_CODE.format(code=code)
            org_id_str = await redis.get(index_key)

            if org_id_str:
                try:
                    org_id = int(org_id_str)
                    return await self.get_by_id(org_id)
                except (ValueError, TypeError) as e:
                    logger.error("[OrgCache] Invalid org ID in code index for %s: %s", code, e)
                    try:
                        await redis.delete(index_key)
                    except REDIS_ERRORS as exc:
                        logger.debug(
                            "Corrupted org code index deletion failed for code %s: %s",
                            code,
                            exc,
                        )
                    return await self._load_from_database(code=code)
        except REDIS_ERRORS as e:
            logger.warning(
                "[OrgCache] Redis error for code %s, falling back to database: %s",
                code,
                e,
            )
            return await self._load_from_database(code=code)

        logger.debug("[OrgCache] Cache miss for org code %s, loading from database", code)
        return await self._load_from_database(code=code)

    async def get_by_invitation_code(self, invite_code: str) -> Optional[Organization]:
        """
        Get organization by invitation code with cache lookup and database fallback.

        Args:
            invite_code: Invitation code

        Returns:
            Organization object or None if not found
        """
        if not is_redis_available():
            masked_invite = f"{invite_code[:8]}***" if len(invite_code) >= 8 else "***"
            logger.debug(
                "[OrgCache] Redis unavailable, loading org by invitation code %s from database",
                masked_invite,
            )
            return await self._load_from_database(invite_code=invite_code)

        redis = get_async_redis()
        if not redis:
            return await self._load_from_database(invite_code=invite_code)

        try:
            index_key = _keys.ORG_BY_INVITE.format(invite_code=invite_code)
            org_id_str = await redis.get(index_key)

            if org_id_str:
                try:
                    org_id = int(org_id_str)
                    return await self.get_by_id(org_id)
                except (ValueError, TypeError) as e:
                    masked_invite = f"{invite_code[:8]}***" if len(invite_code) >= 8 else "***"
                    logger.error(
                        "[OrgCache] Invalid org ID in invite index for %s: %s",
                        masked_invite,
                        e,
                    )
                    try:
                        await redis.delete(index_key)
                    except REDIS_ERRORS as exc:
                        logger.debug("Corrupted org invite index deletion failed: %s", exc)
                    return await self._load_from_database(invite_code=invite_code)
        except REDIS_ERRORS as e:
            masked_invite = f"{invite_code[:8]}***" if len(invite_code) >= 8 else "***"
            logger.warning(
                "[OrgCache] Redis error for invitation code %s, falling back to database: %s",
                masked_invite,
                e,
            )
            return await self._load_from_database(invite_code=invite_code)

        masked_invite = f"{invite_code[:8]}***" if len(invite_code) >= 8 else "***"
        logger.debug(
            "[OrgCache] Cache miss for invitation code %s, loading from database",
            masked_invite,
        )
        return await self._load_from_database(invite_code=invite_code)

    async def cache_org(self, org: Organization) -> bool:
        """
        Cache organization in Redis (non-blocking).

        Writes the org hash and all lookup indexes in a single pipeline
        to avoid multiple round-trips.

        Args:
            org: Organization SQLAlchemy model instance

        Returns:
            True if cached successfully, False otherwise
        """
        if not is_redis_available():
            logger.debug("[OrgCache] Redis unavailable, skipping cache write")
            return False

        redis_client = get_async_redis()
        if not redis_client:
            logger.debug("[OrgCache] Redis client unavailable, skipping cache write")
            return False

        try:
            org_dict = self._serialize_org(org)

            org_id = int(getattr(org, "id", 0))
            org_code = getattr(org, "code", None)
            org_invite = getattr(org, "invitation_code", None)

            org_key = _keys.ORG_BY_ID.format(org_id=org_id)

            async with redis_client.pipeline(transaction=False) as pipe:
                # DELETE before HSET to clear any stale key with wrong type.
                pipe.delete(org_key)
                pipe.hset(org_key, mapping=cast(Mapping[Any, Any], org_dict))
                pipe.expire(org_key, ORG_CACHE_TTL)
                if org_code:
                    pipe.set(_keys.ORG_BY_CODE.format(code=org_code), str(org_id), ex=ORG_CACHE_TTL)
                if org_invite:
                    pipe.set(
                        _keys.ORG_BY_INVITE.format(invite_code=org_invite),
                        str(org_id),
                        ex=ORG_CACHE_TTL,
                    )
                await pipe.execute()

            if org_invite and len(org_invite) >= 8:
                masked_invite = f"{org_invite[:8]}***"
            else:
                masked_invite = "***"
            logger.debug(
                "[OrgCache] Cached org indexes: code %s, invite %s -> ID %s",
                org_code,
                masked_invite,
                org_id,
            )

            return True
        except REDIS_ERRORS as exc:
            logger.warning("[OrgCache] Failed to cache org ID %s: %s", getattr(org, "id", "?"), exc)
            return False

    async def bulk_cache_orgs(self, orgs: List[Organization]) -> int:
        """Cache many organizations in a single Redis pipeline (G9).

        Mirror of :meth:`RedisUserCache.bulk_cache_users` for the org cache.
        Issues one ``MULTI`` round-trip per *batch* (delete + hset + expire +
        code/invite indexes) so the startup loader is bounded by network
        latency once per batch instead of once per row.
        """
        if not orgs:
            return 0
        if not is_redis_available():
            logger.debug("[OrgCache] Redis unavailable, skipping bulk cache write")
            return 0
        redis_client = get_async_redis()
        if not redis_client:
            logger.debug("[OrgCache] Redis client unavailable, skipping bulk cache write")
            return 0

        prepared: List[tuple] = []
        for org in orgs:
            try:
                prepared.append(
                    (
                        int(getattr(org, "id", 0)),
                        self._serialize_org(org),
                        getattr(org, "code", None),
                        getattr(org, "invitation_code", None),
                    )
                )
            except REDIS_ERRORS as exc:
                logger.warning(
                    "[OrgCache] Skipping org %s in bulk write: %s",
                    getattr(org, "id", "?"),
                    exc,
                )

        if not prepared:
            return 0

        try:
            async with redis_client.pipeline(transaction=False) as pipe:
                for org_id, org_dict, code, invite in prepared:
                    org_key = _keys.ORG_BY_ID.format(org_id=org_id)
                    pipe.delete(org_key)
                    pipe.hset(org_key, mapping=cast(Mapping[Any, Any], org_dict))
                    pipe.expire(org_key, ORG_CACHE_TTL)
                    if code:
                        pipe.set(
                            _keys.ORG_BY_CODE.format(code=code),
                            str(org_id),
                            ex=ORG_CACHE_TTL,
                        )
                    if invite:
                        pipe.set(
                            _keys.ORG_BY_INVITE.format(invite_code=invite),
                            str(org_id),
                            ex=ORG_CACHE_TTL,
                        )
                await pipe.execute()
        except REDIS_ERRORS as exc:
            logger.warning("[OrgCache] Bulk pipeline execute failed: %s", exc)
            return 0

        return len(prepared)

    async def invalidate(
        self,
        org_id: int,
        code: Optional[str] = None,
        invite_code: Optional[str] = None,
    ) -> bool:
        """
        Invalidate organization cache entries (non-blocking).

        Deletes org hash and all lookup indexes in a single DELETE command.

        Args:
            org_id: Organization ID (always delete main hash)
            code: Organization code for index deletion (use pre-update value)
            invite_code: Invitation code for index deletion (use pre-update value)

        Returns:
            True if invalidated successfully, False otherwise
        """
        if not is_redis_available():
            logger.debug("[OrgCache] Redis unavailable, skipping cache invalidation")
            return False

        redis_client = get_async_redis()
        if not redis_client:
            return False

        try:
            keys_to_delete = [_keys.ORG_BY_ID.format(org_id=org_id)]
            if code:
                keys_to_delete.append(_keys.ORG_BY_CODE.format(code=code))
            if invite_code:
                keys_to_delete.append(_keys.ORG_BY_INVITE.format(invite_code=invite_code))

            await redis_client.delete(*keys_to_delete)
            logger.info("[OrgCache] Invalidated cache for org ID %s", org_id)
            return True
        except REDIS_ERRORS as exc:
            logger.warning("[OrgCache] Failed to invalidate cache for org ID %s: %s", org_id, exc)
            return False

    async def write_through(self, org: Organization, old_code: Optional[str], old_invite: Optional[str]) -> bool:
        """
        Write-through: invalidate old entries then cache updated org.
        Call only after successful db.commit(). Database is source of truth.

        Args:
            org: Session-attached Organization after db.refresh()
            old_code: Code before update (for index invalidation)
            old_invite: Invitation code before update (for index invalidation)

        Returns:
            True if cache updated successfully
        """
        await self.invalidate(int(getattr(org, "id", 0)), old_code, old_invite)
        return await self.cache_org(org)

    async def recover_after_failed_write_through(
        self,
        org: Organization,
        old_code: Optional[str],
        old_invite: Optional[str],
    ) -> None:
        """Invalidate org cache entries after a failed post-commit write-through."""
        org_id = int(getattr(org, "id", 0))
        await self.invalidate(org_id, old_code, old_invite)
        new_code = getattr(org, "code", None)
        new_invite = getattr(org, "invitation_code", None)
        if new_code != old_code or new_invite != old_invite:
            await self.invalidate(org_id, new_code, new_invite)


class _OrgCacheState:
    """Holds the global OrganizationCache singleton."""

    cache_instance: OrganizationCache | None = None


_org_cache_state = _OrgCacheState()


def get_org_cache() -> OrganizationCache:
    """Get or create global OrganizationCache instance."""
    if _org_cache_state.cache_instance is None:
        _org_cache_state.cache_instance = OrganizationCache()
        logger.info("[OrgCache] Initialized")
    return _org_cache_state.cache_instance


# Convenience alias
org_cache = get_org_cache()
