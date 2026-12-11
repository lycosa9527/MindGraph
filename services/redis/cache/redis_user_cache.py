"""
Redis User Cache Service
========================

High-performance user caching using Redis with write-through pattern.
Database remains source of truth, Redis provides fast read cache.

Features:
- O(1) user lookups by ID or phone
- Automatic database fallback on cache miss
- Write-through pattern (database first, then Redis)
- Non-blocking cache operations
- Comprehensive error handling

Key Schema:
- user:{id} -> Hash with user data
- user:phone:{phone} -> String pointing to user ID (index)

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import json
import logging
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Dict, List, Optional, cast

from sqlalchemy import select

from models.domain.auth import User
from services.redis.cache.redis_cache_stampede import with_stampede_lock
from services.redis.cache.redis_hash_fill import fill_hash_if_absent
from services.redis import keys as _keys
from services.redis.redis_async_client import get_async_redis
from services.redis.redis_client import is_redis_available
from services.utils.error_types import REDIS_ERRORS
from services.utils.quick_access_prompts import clean_quick_access_prompt_overrides
from services.utils.typing_helpers import redis_hash_to_str
from utils.auth.role_constants import ROLE_STUDENT, normalize_role
from utils.db.session_open import system_rls_session, user_rls_session

logger = logging.getLogger(__name__)
USER_CACHE_TTL = _keys.TTL_USER


def user_cache_hash_needs_refresh(data: Mapping[Any, Any]) -> bool:
    """True when a Redis user hash predates fields the deserializer would default.

    Missing keys are not the same as an explicit empty value. A hash written
    before bilingual UI prefs existed would otherwise deserialize as
    bilingual off and overwrite the signed-in user's real setting.
    """
    normalized = redis_hash_to_str(data)
    if "bilingual_ui_enabled" not in normalized:
        return True
    if "quick_access_remote_visible" not in normalized:
        return True
    if "quick_access_prompt_overrides" not in normalized:
        return True
    if normalize_role(normalized.get("role")) != ROLE_STUDENT:
        return False
    return "learning_class_id" not in normalized or "must_change_password" not in normalized


class UserCache:
    """
    Redis-based user caching service.

    Provides fast user lookups with automatic database fallback.
    Uses write-through pattern: database is source of truth, Redis is cache.
    """

    def __init__(self):
        """Initialize UserCache instance."""

    def _serialize_user(self, user: User) -> Dict[str, str]:
        """
        Serialize User object to dict for Redis hash storage.

        Args:
            user: User SQLAlchemy model instance

        Returns:
            Dict with string values for Redis hash
        """
        return {
            "id": str(user.id),
            "phone": user.phone or "",
            "email": getattr(user, "email", None) or "",
            "password_hash": user.password_hash or "",
            "name": user.name or "",
            "organization_id": str(user.organization_id) if user.organization_id else "",
            "avatar": user.avatar or "",
            "role": normalize_role(getattr(user, "role", None)),
            "failed_login_attempts": str(user.failed_login_attempts) if user.failed_login_attempts else "0",
            "locked_until": user.locked_until.isoformat() if user.locked_until else "",
            "created_at": user.created_at.isoformat() if user.created_at else "",
            "last_login": user.last_login.isoformat() if user.last_login else "",
            "ui_language": getattr(user, "ui_language", None) or "",
            "prompt_language": getattr(user, "prompt_language", None) or "",
            "ui_version": getattr(user, "ui_version", None) or "",
            "match_prompt_to_ui": "1" if getattr(user, "match_prompt_to_ui", True) else "0",
            "bilingual_ui_enabled": "1" if getattr(user, "bilingual_ui_enabled", False) else "0",
            "presenter_ui_locale": getattr(user, "presenter_ui_locale", None) or "",
            "allows_simplified_chinese": "1" if getattr(user, "allows_simplified_chinese", True) else "0",
            "email_login_whitelisted_from_cn": "1" if getattr(user, "email_login_whitelisted_from_cn", False) else "0",
            "login_password_set": "1" if getattr(user, "login_password_set", True) else "0",
            "must_change_password": "1" if getattr(user, "must_change_password", False) else "0",
            "learning_class_id": (
                str(user.learning_class_id) if getattr(user, "learning_class_id", None) is not None else ""
            ),
            "education_stage": getattr(user, "education_stage", None) or "",
            "ai_content_level": getattr(user, "ai_content_level", None) or "",
            "v3_ribbon_classic": "1" if getattr(user, "v3_ribbon_classic", False) else "0",
            "v3_ribbon_tab": getattr(user, "v3_ribbon_tab", None) or "",
            "classroom_remote_visible": ("0" if getattr(user, "classroom_remote_visible", None) is False else "1"),
            "quick_access_remote_visible": ("1" if getattr(user, "quick_access_remote_visible", None) is True else "0"),
            "quick_access_prompt_overrides": json.dumps(
                clean_quick_access_prompt_overrides(getattr(user, "quick_access_prompt_overrides", None)),
                ensure_ascii=False,
                sort_keys=True,
            ),
        }

    def _deserialize_user(self, data: dict[bytes | str, bytes | str]) -> User:
        """
        Deserialize dict from Redis hash to User object.

        Args:
            data: Dict from Redis hash_get_all()

        Returns:
            User SQLAlchemy model instance (detached from session)
        """
        normalized = redis_hash_to_str(data)
        user = User()
        user.id = int(normalized.get("id", "0"))
        user.phone = normalized.get("phone") or None
        if user.phone == "":
            user.phone = None
        user.email = normalized.get("email") or None
        if user.email == "":
            user.email = None
        user.password_hash = normalized.get("password_hash") or ""
        user.name = normalized.get("name") or None
        org_id_val = normalized.get("organization_id")
        user.organization_id = int(org_id_val) if org_id_val else None
        user.avatar = normalized.get("avatar") or None
        user.role = normalize_role(normalized.get("role"))
        user.failed_login_attempts = int(normalized.get("failed_login_attempts", "0"))

        # Parse datetime fields
        if normalized.get("locked_until"):
            try:
                user.locked_until = datetime.fromisoformat(normalized["locked_until"])
            except (ValueError, TypeError):
                user.locked_until = None
        else:
            user.locked_until = None

        if normalized.get("created_at"):
            try:
                user.created_at = datetime.fromisoformat(normalized["created_at"])
            except (ValueError, TypeError):
                user.created_at = datetime.now(UTC)
        else:
            user.created_at = datetime.now(UTC)

        if normalized.get("last_login"):
            try:
                user.last_login = datetime.fromisoformat(normalized["last_login"])
            except (ValueError, TypeError):
                user.last_login = None
        else:
            user.last_login = None

        user.ui_language = normalized.get("ui_language") or None
        user.prompt_language = normalized.get("prompt_language") or None
        user.ui_version = normalized.get("ui_version") or None
        mp = normalized.get("match_prompt_to_ui", "1")
        user.match_prompt_to_ui = mp not in ("0", "false", "False")
        bilingual = normalized.get("bilingual_ui_enabled", "0")
        user.bilingual_ui_enabled = bilingual in ("1", "true", "True")
        user.presenter_ui_locale = normalized.get("presenter_ui_locale") or None
        asc = normalized.get("allows_simplified_chinese", "1")
        user.allows_simplified_chinese = asc not in ("0", "false", "False")

        wl = normalized.get("email_login_whitelisted_from_cn", "0")
        user.email_login_whitelisted_from_cn = wl in ("1", "true", "True")

        lp = normalized.get("login_password_set", "1")
        user.login_password_set = lp not in ("0", "false", "False")

        mcp = normalized.get("must_change_password", "0")
        user.must_change_password = mcp in ("1", "true", "True")
        class_id_val = normalized.get("learning_class_id") or ""
        user.learning_class_id = int(class_id_val) if class_id_val else None

        user.education_stage = normalized.get("education_stage") or None
        user.ai_content_level = normalized.get("ai_content_level") or None
        ribbon_classic = normalized.get("v3_ribbon_classic", "0")
        user.v3_ribbon_classic = ribbon_classic in ("1", "true", "True")
        user.v3_ribbon_tab = normalized.get("v3_ribbon_tab") or None
        remote_visible = normalized.get("classroom_remote_visible", "1")
        user.classroom_remote_visible = remote_visible not in ("0", "false", "False")
        quick_visible = normalized.get("quick_access_remote_visible", "0")
        user.quick_access_remote_visible = quick_visible in ("1", "true", "True")
        prompt_raw = normalized.get("quick_access_prompt_overrides", "")
        parsed_prompts: object = None
        if prompt_raw:
            try:
                parsed_prompts = json.loads(prompt_raw)
            except json.JSONDecodeError:
                parsed_prompts = None
        user.quick_access_prompt_overrides = clean_quick_access_prompt_overrides(parsed_prompts) or None

        return user

    async def _read_cached_by_id(self, user_id: int) -> Optional[User]:
        """Re-read cached user hash by ID without DB fallback (G6 loser path)."""
        redis = get_async_redis()
        if redis is None:
            return None
        try:
            cached = await redis.hgetall(_keys.USER_BY_ID.format(user_id=user_id))
        except REDIS_ERRORS:
            return None
        if not cached:
            return None
        try:
            if user_cache_hash_needs_refresh(cached):
                return None
            return self._deserialize_user(cached)
        except REDIS_ERRORS:
            return None
        except (KeyError, ValueError, TypeError):
            return None

    async def _read_cached_by_phone(self, phone: str) -> Optional[User]:
        """Re-read cached user via phone index (G6 loser path)."""
        redis = get_async_redis()
        if redis is None:
            return None
        try:
            user_id_str = await redis.get(_keys.USER_BY_PHONE.format(phone=phone))
        except REDIS_ERRORS:
            return None
        if not user_id_str:
            return None
        try:
            return await self._read_cached_by_id(int(user_id_str))
        except (ValueError, TypeError):
            return None

    async def _read_cached_by_email(self, email: str) -> Optional[User]:
        """Re-read cached user via email index (G6 loser path)."""
        redis = get_async_redis()
        if redis is None:
            return None
        try:
            user_id_str = await redis.get(_keys.USER_BY_EMAIL.format(email=email))
        except REDIS_ERRORS:
            return None
        if not user_id_str:
            return None
        try:
            return await self._read_cached_by_id(int(user_id_str))
        except (ValueError, TypeError):
            return None

    async def _query_database(
        self,
        user_id: Optional[int] = None,
        phone: Optional[str] = None,
        email: Optional[str] = None,
    ) -> Optional[User]:
        """Inner DB load — runs under the stampede lock when one was acquired.

        The Redis write happens after the session closes. ``cache_user`` waits
        on the Redis connect timeout when Redis is down, and holding the
        transaction open across that wait trips
        ``idle_in_transaction_session_timeout``.
        """
        user: Optional[User] = None
        ctx_mgr = user_rls_session(int(user_id)) if user_id else system_rls_session()
        async with ctx_mgr as db:
            if user_id:
                result = await db.execute(select(User).where(User.id == user_id))
                user = result.scalar_one_or_none()
            elif phone:
                result = await db.execute(select(User).where(User.phone == phone))
                user = result.scalar_one_or_none()
            elif email:
                result = await db.execute(select(User).where(User.email == email))
                user = result.scalar_one_or_none()
            else:
                return None

        if user is not None:
            await self.cache_user_if_absent(user)
        return user

    async def _load_from_database(
        self,
        user_id: Optional[int] = None,
        phone: Optional[str] = None,
        email: Optional[str] = None,
    ) -> Optional[User]:
        """
        Load user from database, protected against cache stampedes (G6).

        Args:
            user_id: User ID to load (if provided)
            phone: Phone number to load (if provided)
            email: Normalized email to load (if provided)

        Returns:
            User object or None if not found
        """
        if user_id:
            cache_key = _keys.USER_BY_ID.format(user_id=user_id)

            async def _reader() -> Optional[User]:
                return await self._read_cached_by_id(user_id)

        elif phone:
            cache_key = _keys.USER_BY_PHONE.format(phone=phone)

            async def _reader() -> Optional[User]:
                return await self._read_cached_by_phone(phone)

        elif email:
            cache_key = _keys.USER_BY_EMAIL.format(email=email)

            async def _reader() -> Optional[User]:
                return await self._read_cached_by_email(email)

        else:
            return None

        async def _loader() -> Optional[User]:
            return await self._query_database(user_id=user_id, phone=phone, email=email)

        return await with_stampede_lock(cache_key, _loader, _reader)

    async def get_by_id(self, user_id: int) -> Optional[User]:
        """
        Get user by ID with cache lookup and database fallback.

        Args:
            user_id: User ID

        Returns:
            User object or None if not found
        """
        if not is_redis_available():
            logger.debug(
                "[UserCache] Redis unavailable, loading user ID %s from database",
                user_id,
            )
            return await self._load_from_database(user_id=user_id)

        redis = get_async_redis()
        if not redis:
            return await self._load_from_database(user_id=user_id)

        try:
            key = _keys.USER_BY_ID.format(user_id=user_id)
            cached = await redis.hgetall(key)

            if cached:
                try:
                    # Legacy student hashes omitted Learning Space fields; refresh once.
                    if user_cache_hash_needs_refresh(cached):
                        await redis.delete(key)
                        return await self._load_from_database(user_id=user_id)
                    user = self._deserialize_user(cached)
                    return user
                except (KeyError, ValueError, TypeError) as e:
                    logger.error(
                        "[UserCache] Corrupted cache for user ID %s: %s",
                        user_id,
                        e,
                        exc_info=True,
                    )
                    try:
                        await redis.delete(key)
                    except REDIS_ERRORS as exc:
                        logger.debug(
                            "Corrupted user cache entry deletion failed for user ID %s: %s",
                            user_id,
                            exc,
                        )
                    return await self._load_from_database(user_id=user_id)
        except REDIS_ERRORS as exc:
            logger.warning(
                "[UserCache] Redis error for user ID %s, falling back to database: %s",
                user_id,
                exc,
            )
            return await self._load_from_database(user_id=user_id)

        logger.debug("[UserCache] Cache miss for user ID %s, loading from database", user_id)
        return await self._load_from_database(user_id=user_id)

    async def get_by_email(self, email: str) -> Optional[User]:
        """
        Get user by normalized email with cache lookup and database fallback.

        Args:
            email: Normalized lowercase email

        Returns:
            User object or None if not found
        """
        if not is_redis_available():
            return await self._load_from_database(email=email)

        redis = get_async_redis()
        if not redis:
            return await self._load_from_database(email=email)

        try:
            index_key = _keys.USER_BY_EMAIL.format(email=email)
            user_id_str = await redis.get(index_key)

            if user_id_str:
                try:
                    user_id = int(user_id_str)
                    return await self.get_by_id(user_id)
                except (ValueError, TypeError):
                    try:
                        await redis.delete(index_key)
                    except REDIS_ERRORS as exc:
                        logger.debug("Corrupted user email index deletion failed: %s", exc)
                    return await self._load_from_database(email=email)
        except REDIS_ERRORS as exc:
            logger.warning(
                "[UserCache] Redis error for email lookup, falling back to database: %s",
                exc,
            )
            return await self._load_from_database(email=email)

        return await self._load_from_database(email=email)

    async def get_by_phone(self, phone: str) -> Optional[User]:
        """
        Get user by phone number with cache lookup and database fallback.

        Args:
            phone: Phone number

        Returns:
            User object or None if not found
        """
        if not is_redis_available():
            phone_masked = phone[:3] + "***" + phone[-4:]
            logger.debug(
                "[UserCache] Redis unavailable, loading user by phone %s from database",
                phone_masked,
            )
            return await self._load_from_database(phone=phone)

        redis = get_async_redis()
        if not redis:
            return await self._load_from_database(phone=phone)

        try:
            index_key = _keys.USER_BY_PHONE.format(phone=phone)
            user_id_str = await redis.get(index_key)

            if user_id_str:
                try:
                    user_id = int(user_id_str)
                    return await self.get_by_id(user_id)
                except (ValueError, TypeError) as e:
                    phone_masked = phone[:3] + "***" + phone[-4:]
                    logger.error(
                        "[UserCache] Invalid user ID in phone index for %s: %s",
                        phone_masked,
                        e,
                    )
                    try:
                        await redis.delete(index_key)
                    except REDIS_ERRORS as exc:
                        logger.debug("Corrupted user phone index deletion failed: %s", exc)
                    return await self._load_from_database(phone=phone)
        except REDIS_ERRORS as e:
            phone_masked = phone[:3] + "***" + phone[-4:]
            logger.warning(
                "[UserCache] Redis error for phone %s, falling back to database: %s",
                phone_masked,
                e,
            )
            return await self._load_from_database(phone=phone)

        phone_masked = phone[:3] + "***" + phone[-4:]
        logger.debug("[UserCache] Cache miss for phone %s, loading from database", phone_masked)
        return await self._load_from_database(phone=phone)

    async def cache_user(self, user: User) -> bool:
        """
        Cache user in Redis (non-blocking).

        Writes the user hash and phone index in a single pipeline
        to avoid multiple round-trips.

        Args:
            user: User SQLAlchemy model instance

        Returns:
            True if cached successfully, False otherwise
        """
        if not is_redis_available():
            logger.debug("[UserCache] Redis unavailable, skipping cache write")
            return False

        redis_client = get_async_redis()
        if not redis_client:
            logger.debug("[UserCache] Redis client unavailable, skipping cache write")
            return False

        try:
            user_dict = self._serialize_user(user)
            user_key = _keys.USER_BY_ID.format(user_id=user.id)

            async with redis_client.pipeline(transaction=False) as pipe:
                # DELETE before HSET to clear any stale key with wrong type.
                pipe.delete(user_key)
                pipe.hset(user_key, mapping=cast(Mapping[Any, Any], user_dict))
                pipe.expire(user_key, USER_CACHE_TTL)
                if user.phone:
                    phone_index_key = _keys.USER_BY_PHONE.format(phone=user.phone)
                    pipe.set(phone_index_key, str(user.id), ex=USER_CACHE_TTL)
                user_email = getattr(user, "email", None)
                if user_email:
                    email_index_key = _keys.USER_BY_EMAIL.format(email=user_email)
                    pipe.set(email_index_key, str(user.id), ex=USER_CACHE_TTL)
                await pipe.execute()

            phone_prefix = user.phone[:3] if user.phone and len(user.phone) >= 3 else "***"
            phone_suffix = user.phone[-4:] if user.phone and len(user.phone) >= 4 else ""
            phone_masked = phone_prefix + "***" + phone_suffix
            logger.debug("[UserCache] Cached user ID %s (phone: %s)", user.id, phone_masked)

            return True
        except REDIS_ERRORS as exc:
            logger.warning("[UserCache] Failed to cache user ID %s: %s", user.id, exc)
            return False

    async def cache_user_if_absent(self, user: User) -> bool:
        """Cache-aside fill after a DB read: never replaces a hash a writer stored."""
        if not is_redis_available():
            return False
        redis_client = get_async_redis()
        if not redis_client:
            return False
        index_keys = []
        if user.phone:
            index_keys.append(_keys.USER_BY_PHONE.format(phone=user.phone))
        user_email = getattr(user, "email", None)
        if user_email:
            index_keys.append(_keys.USER_BY_EMAIL.format(email=user_email))
        try:
            return await fill_hash_if_absent(
                redis_client,
                _keys.USER_BY_ID.format(user_id=user.id),
                self._serialize_user(user),
                index_keys,
                str(user.id),
                USER_CACHE_TTL,
            )
        except REDIS_ERRORS as exc:
            logger.warning("[UserCache] Cache-aside fill failed for user ID %s: %s", user.id, exc)
            return False

    async def bulk_cache_users(self, users: List[User]) -> int:
        """Cache many users in a single Redis pipeline (G9).

        Used by the startup cache loader to amortise the per-user round-trip
        cost: one ``MULTI`` round-trip per *batch* instead of one per user.
        Returns the number of users we attempted to write — the caller is
        expected to compare against ``len(users)`` to detect partial failure.

        Behaves like ``cache_user`` per record (delete-then-hset, plus phone
        and email indexes when present), but keeps the entire batch in a
        single non-transactional pipeline so a single bad record cannot abort
        the rest.
        """
        if not users:
            return 0
        if not is_redis_available():
            logger.debug("[UserCache] Redis unavailable, skipping bulk cache write")
            return 0
        redis_client = get_async_redis()
        if not redis_client:
            logger.debug("[UserCache] Redis client unavailable, skipping bulk cache write")
            return 0

        prepared: List[tuple] = []
        for user in users:
            try:
                prepared.append(
                    (
                        int(user.id),
                        self._serialize_user(user),
                        getattr(user, "phone", None),
                        getattr(user, "email", None),
                    )
                )
            except REDIS_ERRORS as exc:
                logger.warning(
                    "[UserCache] Skipping user %s in bulk write: %s",
                    getattr(user, "id", "?"),
                    exc,
                )

        if not prepared:
            return 0

        try:
            async with redis_client.pipeline(transaction=False) as pipe:
                for user_id, user_dict, phone, email in prepared:
                    user_key = _keys.USER_BY_ID.format(user_id=user_id)
                    pipe.delete(user_key)
                    pipe.hset(user_key, mapping=cast(Mapping[Any, Any], user_dict))
                    pipe.expire(user_key, USER_CACHE_TTL)
                    if phone:
                        pipe.set(
                            _keys.USER_BY_PHONE.format(phone=phone),
                            str(user_id),
                            ex=USER_CACHE_TTL,
                        )
                    if email:
                        pipe.set(
                            _keys.USER_BY_EMAIL.format(email=email),
                            str(user_id),
                            ex=USER_CACHE_TTL,
                        )
                await pipe.execute()
        except REDIS_ERRORS as exc:
            logger.warning("[UserCache] Bulk pipeline execute failed: %s", exc)
            return 0

        return len(prepared)

    async def invalidate(self, user_id: int, phone: Optional[str] = None, email: Optional[str] = None) -> bool:
        """
        Invalidate user cache entries (non-blocking).

        Deletes the user hash and phone index in a single pipeline.

        Args:
            user_id: User ID
            phone: Phone number
            email: Normalized email

        Returns:
            True if invalidated successfully, False otherwise
        """
        if not is_redis_available():
            logger.debug("[UserCache] Redis unavailable, skipping cache invalidation")
            return False

        redis_client = get_async_redis()
        if not redis_client:
            return False

        try:
            user_key = _keys.USER_BY_ID.format(user_id=user_id)
            keys_to_delete = [user_key]
            if phone:
                keys_to_delete.append(_keys.USER_BY_PHONE.format(phone=phone))
            if email:
                keys_to_delete.append(_keys.USER_BY_EMAIL.format(email=email))

            await redis_client.delete(*keys_to_delete)

            logger.info("[UserCache] Invalidated cache for user ID %s", user_id)
            return True
        except REDIS_ERRORS as exc:
            logger.warning(
                "[UserCache] Failed to invalidate cache for user ID %s: %s",
                user_id,
                exc,
            )
            return False


class _UserCacheState:
    """Holds the global UserCache singleton."""

    cache_instance: UserCache | None = None


_user_cache_state = _UserCacheState()


def get_user_cache() -> UserCache:
    """Get or create global UserCache instance."""
    if _user_cache_state.cache_instance is None:
        _user_cache_state.cache_instance = UserCache()
        logger.info("[UserCache] Initialized")
    return _user_cache_state.cache_instance


# Convenience alias
user_cache = get_user_cache()
