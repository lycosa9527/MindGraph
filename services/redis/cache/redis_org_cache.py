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
from typing import Any, Dict, List, Optional

from redis.exceptions import WatchError
from sqlalchemy import select

from models.domain.auth import EXTRA_MEMBER_SEATS_MAX, Organization
from services.redis.cache.redis_cache_stampede import with_stampede_lock
from services.redis.cache.redis_hash_fill import EntityHash, invalidate_hash, read_index, warm_hashes
from services.redis import keys as _keys
from services.redis.redis_async_client import get_async_redis
from services.redis.redis_client import is_redis_available
from services.utils.error_types import DATABASE_ERRORS, REDIS_ERRORS
from services.utils.typing_helpers import redis_hash_to_str
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)
ORG_CACHE_TTL = _keys.TTL_ORG
# Hashes written before this field existed must miss and reload, or school
# hosts stay blank until the 24h TTL expires.
_ORG_HASH_SCHEMA_FIELD = "city"
_ORG_SSO_LOCKED_FIELD = "sso_locked"
_ORG_INSTITUTION_TYPE_FIELD = "institution_type"
# Bumped when expires_at moved to UTC digits, so a hash from the old clock reloads.
_ORG_EXPIRES_CLOCK_FIELD = "expires_clock"


def _org_keys(org_id: int, code: str | None, invite_code: str | None) -> list[str]:
    """Return the primary hash followed by any previous lookup keys."""
    keys = [_keys.ORG_BY_ID.format(org_id=org_id)]
    if code:
        keys.append(_keys.ORG_BY_CODE.format(code=code))
    if invite_code:
        keys.append(_keys.ORG_BY_INVITE.format(invite_code=invite_code))
    return keys


class OrganizationCache:
    """
    Redis-based organization caching service.

    Provides fast organization lookups with automatic database fallback.
    Uses write-through pattern: database is source of truth, Redis is cache.
    """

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
            "city": str(getattr(org, "city", None) or ""),
            "institution_type": str(getattr(org, "institution_type", None) or ""),
            "public_subdomain": str(getattr(org, "public_subdomain", None) or ""),
            "mindmate_agent_name": str(getattr(org, "mindmate_agent_name", None) or ""),
            "mindmate_agent_alias": str(getattr(org, "mindmate_agent_alias", None) or ""),
            "mindmate_agent_avatar_url": str(getattr(org, "mindmate_agent_avatar_url", None) or ""),
            "invitation_code": str(getattr(org, "invitation_code", None) or ""),
            "created_at": created_at_val.isoformat() if created_at_val else "",
            "expires_at": expires_at_val.isoformat() if expires_at_val else "",
            _ORG_EXPIRES_CLOCK_FIELD: "utc",
            "is_active": "1" if is_active_val else "0",
            "sso_locked": "1" if getattr(org, "sso_locked", False) else "0",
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
        return (
            _ORG_HASH_SCHEMA_FIELD in normalized
            and _ORG_EXPIRES_CLOCK_FIELD in normalized
            and _ORG_SSO_LOCKED_FIELD in normalized
            and _ORG_INSTITUTION_TYPE_FIELD in normalized
        )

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
        if hasattr(Organization, "city"):
            setattr(org, "city", normalized.get("city") or None)
        if hasattr(Organization, "institution_type"):
            setattr(org, "institution_type", normalized.get("institution_type") or None)
        if hasattr(Organization, "public_subdomain"):
            setattr(org, "public_subdomain", normalized.get("public_subdomain") or None)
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

        if hasattr(Organization, "sso_locked"):
            setattr(org, "sso_locked", normalized.get("sso_locked", "0") == "1")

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
        """Read a current hash only. Leave PostgreSQL fallback to the caller."""
        if not is_redis_available():
            return None
        key = _keys.ORG_BY_ID.format(org_id=org_id)
        try:
            redis = get_async_redis()
            if redis is None:
                return None
            cached = await redis.hgetall(key)
            if not cached:
                return None
            if self._hash_schema_current(cached):
                row = self._deserialize_org(cached)
                if row.id == org_id:
                    return row
            await redis.delete(key)
        except REDIS_ERRORS as exc:
            logger.debug("[OrganizationCache] Read failed for ID %s: %s", org_id, exc)
        return None

    async def _read_cached_by_code(self, code: str) -> Optional[Organization]:
        """Validate the secondary index against the cached code."""
        if not is_redis_available():
            return None
        return await read_index(
            get_async_redis(),
            _keys.ORG_BY_CODE.format(code=code),
            self._read_cached_by_id,
            lambda row: row.code == code,
        )

    async def _read_cached_by_invite(self, invite_code: str) -> Optional[Organization]:
        """Validate the secondary index against the cached invitation_code."""
        if not is_redis_available():
            return None
        return await read_index(
            get_async_redis(),
            _keys.ORG_BY_INVITE.format(invite_code=invite_code),
            self._read_cached_by_id,
            lambda row: row.invitation_code == invite_code,
        )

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
            await self.cache_org(org)
        return org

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
        """Load by primary key with a database fallback."""
        cached = await self._read_cached_by_id(org_id)
        return cached if cached is not None else await self._load_from_database(org_id=org_id)

    async def get_by_code(self, code: str) -> Optional[Organization]:
        """Load by code; a stale or missing index must query that same column."""
        cached = await self._read_cached_by_code(code)
        return cached if cached is not None else await self._load_from_database(code=code)

    async def get_by_invitation_code(self, invite_code: str) -> Optional[Organization]:
        """Load by invitation_code; a stale or missing index must query that same column."""
        cached = await self._read_cached_by_invite(invite_code)
        return cached if cached is not None else await self._load_from_database(invite_code=invite_code)

    def _entry(self, org: Organization) -> EntityHash:
        """Derive lookup keys from the exact fields stored in the hash."""
        fields = self._serialize_org(org)
        indexes: dict[str, str] = {}
        if fields["code"]:
            indexes["code"] = _keys.ORG_BY_CODE.format(code=fields["code"])
        if fields["invitation_code"]:
            indexes["invitation_code"] = _keys.ORG_BY_INVITE.format(invite_code=fields["invitation_code"])
        return EntityHash(_keys.ORG_BY_ID.format(org_id=fields["id"]), fields, indexes, ORG_CACHE_TTL)

    async def cache_org(self, org: Organization) -> bool:
        """Fill from a read or creation without overwriting a later update."""
        if not is_redis_available():
            return False
        try:
            return await self._entry(org).store(get_async_redis(), replace=False)
        except REDIS_ERRORS as exc:
            logger.warning("[OrganizationCache] Fill failed for ID %s: %s", org.id, exc)
            return False

    async def bulk_cache_orgs(self, orgs: List[Organization]) -> int:
        """Warm a page of rows using the same conditions as read-through fills."""
        return await warm_hashes(get_async_redis(), (self._entry(row) for row in orgs))

    async def invalidate(
        self,
        org_id: int,
        code: Optional[str] = None,
        invite_code: Optional[str] = None,
        *,
        deleted: bool = False,
    ) -> bool:
        """
        Invalidate organization cache entries (non-blocking).

        Atomically remove the hash and only indexes still owned by this organization.

        Args:
            org_id: Organization ID (always delete main hash)
            code: Organization code for index deletion (use pre-update value)
            invite_code: Invitation code for index deletion (use pre-update value)
            deleted: Block stale fills for one cache lifetime after a hard delete.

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
            keys_to_delete = _org_keys(org_id, code, invite_code)
            await invalidate_hash(redis_client, keys_to_delete, org_id, ORG_CACHE_TTL if deleted else 0)
            logger.info("[OrgCache] Invalidated cache for org ID %s", org_id)
            return True
        except REDIS_ERRORS as exc:
            logger.warning("[OrgCache] Failed to invalidate cache for org ID %s: %s", org_id, exc)
            return False

    async def write_through(self, org: Organization, old_code: Optional[str], old_invite: Optional[str]) -> bool:
        """Publish the current committed row, never the request's pre-edit snapshot.

        Watch before reading PostgreSQL so a delayed publisher cannot undo a
        newer publication. On contention reload once, then let the caller evict.
        """
        if not is_redis_available():
            return False
        org_id = org.id
        keys = _org_keys(org_id, old_code, old_invite)
        for _ in range(2):
            try:
                async with get_async_redis().pipeline(transaction=True) as pipe:
                    await pipe.watch(keys[0])
                    async with system_rls_session() as db:
                        current = await db.get(Organization, org_id)
                    if current is None:
                        return False
                    pipe.multi()
                    await invalidate_hash(pipe, keys, org_id, 0)
                    await self._entry(current).store(pipe, replace=True)
                    results = await pipe.execute()
                    return bool(results[-1])
            except WatchError:
                continue
            except (*DATABASE_ERRORS, *REDIS_ERRORS) as exc:
                logger.warning("[OrgCache] Failed to publish committed org ID %s: %s", org_id, exc)
                return False
        return False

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
