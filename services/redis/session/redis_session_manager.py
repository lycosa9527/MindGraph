"""
Redis Session Manager Service
=============================

Manages user sessions in Redis with support for multiple concurrent sessions.
Allows up to MAX_CONCURRENT_SESSIONS devices to be logged in at the same time.

Features:
- Store active JWT token sessions (supports multiple concurrent sessions)
- Automatically remove oldest sessions when max is exceeded
- Track session invalidation notifications
- Validate session tokens on each request

Key Schema:
- session:user:set:{user_id} -> SET of "timestamp:device_hash:token_hash"
- session_invalidated:{user_id}:{token_hash} -> kick notice (access-token TTL)
- session:evicted_device:{user_id}:{device_hash} -> fence (longest automatic login lifetime)

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import hashlib
import json
import logging
import os
import time
from datetime import UTC, datetime
from typing import Any, Dict, Optional

from services.library.course_resource_handoff import revoke_course_sessions_for_user
from services.redis import keys as _keys
from services.redis.redis_async_client import get_async_redis
from services.redis.redis_async_ops import AsyncRedisOps
from services.redis.redis_client import is_redis_available
from services.redis.session.session_store_lua import (
    FIFO_KICK_REASON,
    STORE_SESSION_LUA,
    evicted_device_key_prefix,
    invalidation_notice_key_prefix,
    is_device_kicked_eval_result,
)
from services.utils.error_types import REDIS_ERRORS
from services.utils.typing_helpers import redis_decode_required
from utils.auth.config import SCHOOL_SSO_COOKIE_DAYS
from utils.auth.tokens import device_binding_matches

logger = logging.getLogger(__name__)

# Session TTL / limit constants (key patterns come from _keys).

# TTL constants sourced from central registry.
ACCESS_TOKEN_EXPIRY_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRY_MINUTES", "60"))
SESSION_TTL_SECONDS = _keys.TTL_ACCESS_SESSION

REFRESH_TOKEN_EXPIRY_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRY_DAYS", "7"))
REFRESH_TOKEN_TTL_SECONDS = _keys.TTL_REFRESH_TOKEN
DEVICE_FENCE_TTL_SECONDS = max(REFRESH_TOKEN_TTL_SECONDS, SCHOOL_SSO_COOKIE_DAYS * 86400)

# Maximum concurrent sessions per user (default: 5 devices)
MAX_CONCURRENT_SESSIONS = int(os.getenv("MAX_CONCURRENT_SESSIONS", "5"))


def _hash_token(token: str) -> str:
    """Generate SHA256 hash of token for secure storage."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _get_session_key(user_id: int) -> str:
    """Get session key."""
    return _keys.SESSION_USER.format(user_id=user_id)


def _get_session_set_key(user_id: int) -> str:
    """Get session set key."""
    return _keys.SESSION_USER_SET.format(user_id=user_id)


def _get_invalidation_notification_key(user_id: int, token_hash: str) -> str:
    """Get invalidation notification key."""
    return _keys.SESSION_INVALIDATED.format(user_id=user_id, token_hash=token_hash)


def _session_entry_timestamp(entry: str) -> float:
    """Parse the leading unix timestamp from a session set member."""
    colon = entry.find(":")
    if colon <= 0:
        return 0.0
    try:
        return float(entry[:colon])
    except ValueError:
        return 0.0


def select_oldest_sessions_to_evict(
    entries: list[str],
    new_entry: str,
    max_sessions: int,
) -> list[str]:
    """
    Choose oldest session members to drop so the set fits ``max_sessions``.

    The newly stored ``new_entry`` is never evicted — a new device login must
    always keep its slot, even when timestamps tie or the new prefix is malformed.
    """
    keep_limit = max_sessions if max_sessions >= 1 else 1
    excess = len(entries) - keep_limit
    if excess <= 0:
        return []

    ordered = sorted(
        entries,
        key=lambda item: (_session_entry_timestamp(item), item == new_entry),
    )
    evicted: list[str] = []
    for item in ordered:
        if len(evicted) >= excess:
            break
        if item != new_entry:
            evicted.append(item)
    return evicted


def select_oldest_refresh_hashes_to_revoke(
    tokens_with_time: list[tuple[str, str]],
    protect_token_hash: str,
    max_sessions: int,
) -> list[str]:
    """
    Choose oldest refresh hashes to drop so the set fits ``max_sessions``.

    ``protect_token_hash`` is never revoked — the login that just succeeded
    keeps its refresh token. Successive overflows are FIFO: first extra login
    drops the oldest, the next extra login drops the next oldest.
    """
    keep_limit = max_sessions if max_sessions >= 1 else 1
    excess = len(tokens_with_time) - keep_limit
    if excess <= 0:
        return []

    protected = protect_token_hash or ""
    revocable = [
        (token_hash, created_at)
        for token_hash, created_at in tokens_with_time
        if not protected or token_hash != protected
    ]
    revocable.sort(key=lambda item: item[1])
    return [token_hash for token_hash, _created_at in revocable[:excess]]


def _as_session_entry_list(raw: object) -> list[bytes | str]:
    """Normalize a Redis EVAL return into session-entry values."""
    if raw is None:
        return []
    if isinstance(raw, (bytes, str)):
        return [raw]
    if isinstance(raw, (list, tuple)):
        return [item for item in raw if isinstance(item, (bytes, str))]
    return []


class RedisSessionManager:
    """
    Redis-based session manager with support for multiple concurrent sessions.

    Thread-safe: All operations use Redis atomic commands.
    Graceful degradation: Falls back gracefully if Redis unavailable.
    """

    def __init__(self):
        """Initialize session manager."""

    def _use_redis(self) -> bool:
        """Check if Redis should be used."""
        return is_redis_available()

    def _parse_session_entry(self, session_entry: bytes | str) -> tuple[float, str, str]:
        """
        Parse a session entry string into its components.

        Supports two formats:
        - New format: timestamp:device_hash:token_hash
        - Legacy format: timestamp:token_hash (device_hash will be empty)

        Args:
            session_entry: Session entry string from Redis

        Returns:
            Tuple of (timestamp, device_hash, token_hash)
        """
        session_text = redis_decode_required(session_entry)
        parts = session_text.split(":")
        if len(parts) >= 3:
            # New format: timestamp:device_hash:token_hash
            try:
                timestamp = float(parts[0])
                device_hash = parts[1]
                token_hash = ":".join(parts[2:])  # Handle token hashes that might contain ':'
                return timestamp, device_hash, token_hash
            except ValueError:
                # Invalid timestamp, treat as legacy
                pass

        if len(parts) == 2:
            # Legacy format: timestamp:token_hash
            try:
                timestamp = float(parts[0])
                return timestamp, "", redis_decode_required(parts[1])
            except ValueError:
                # Invalid timestamp
                return 0.0, "", session_text

        # Unknown format
        return 0.0, "", session_text

    async def store_session(
        self,
        user_id: int,
        token: str,
        device_hash: str = "",
        allow_multiple: bool = True,
        *,
        reject_if_evicted: bool = False,
    ) -> bool:
        """
        Store active session for user.

        Supports multiple concurrent sessions up to MAX_CONCURRENT_SESSIONS.
        When the limit is exceeded, oldest sessions are automatically removed.

        Uses an atomic Lua script (single round-trip) to eliminate the race
        window between reading the session count and evicting old entries.

        Args:
            user_id: User ID
            token: JWT token string
            device_hash: Device fingerprint hash (for same-device session replacement)
            allow_multiple: If True (default), allow up to MAX_CONCURRENT_SESSIONS concurrent sessions
            reject_if_evicted: If True, a FIFO/manual kick fence blocks re-entry
                (refresh). Login leaves this False so the same browser can sign in again.

        Returns:
            True if stored successfully, False otherwise
        """
        device_hash_preview = device_hash[:8] if device_hash else "none"
        logger.debug(
            "[Session] store_session called: user=%s, device_hash=%s..., allow_multiple=%s",
            user_id,
            device_hash_preview,
            allow_multiple,
        )

        if not self._use_redis():
            logger.info(
                "[Session] Redis unavailable, skipping session storage for user %s",
                user_id,
            )
            return False

        try:
            token_hash = _hash_token(token)
            redis = get_async_redis()
            if not redis:
                logger.info("[Session] Redis connection failed for user %s", user_id)
                return False

            if allow_multiple:
                session_set_key = _get_session_set_key(user_id)

                # Migration: remove legacy single-session key if present.
                old_session_key = _get_session_key(user_id)
                if await redis.exists(old_session_key):
                    await redis.delete(old_session_key)
                    logger.info(
                        "[Session] Migrated user %s from single-session to multi-session mode",
                        user_id,
                    )

                current_time = time.time()
                token_entry = f"{current_time}:{device_hash}:{token_hash}"
                notice_json = json.dumps(
                    {
                        "timestamp": datetime.now(tz=UTC).isoformat(),
                        "ip_address": "unknown",
                        "reason": FIFO_KICK_REASON,
                    }
                )
                admit_evicted = "0" if reject_if_evicted else "1"

                try:
                    evicted_entries = await redis.eval(
                        STORE_SESSION_LUA,
                        1,
                        session_set_key,
                        token_entry,
                        str(SESSION_TTL_SECONDS),
                        str(MAX_CONCURRENT_SESSIONS),
                        device_hash,
                        str(current_time),
                        evicted_device_key_prefix(user_id),
                        invalidation_notice_key_prefix(user_id),
                        notice_json,
                        admit_evicted,
                        str(DEVICE_FENCE_TTL_SECONDS),
                    )
                except REDIS_ERRORS as lua_exc:
                    logger.error(
                        "[Session] Atomic store_session failed for user %s: %s",
                        user_id,
                        lua_exc,
                    )
                    return False

                if is_device_kicked_eval_result(evicted_entries):
                    logger.info(
                        "[Session] store_session blocked (device kicked): user=%s, device=%s...",
                        user_id,
                        device_hash_preview,
                    )
                    return False

                await self._apply_evicted_sessions(user_id, evicted_entries)

                logger.debug("[Session] Stored session for user %s", user_id)
                return True

            # Single session mode: Use single key-value (legacy mode)
            session_key = _get_session_key(user_id)
            success = await AsyncRedisOps.set_with_ttl(session_key, token_hash, SESSION_TTL_SECONDS)

            if success:
                logger.debug(
                    "[Session] Stored session for user %s (TTL: %ss)",
                    user_id,
                    SESSION_TTL_SECONDS,
                )
            else:
                logger.warning("[Session] Failed to store session for user %s", user_id)

            return success
        except REDIS_ERRORS as e:
            logger.error(
                "[Session] Error storing session for user %s: %s",
                user_id,
                e,
                exc_info=True,
            )
            return False

    async def get_session_token(self, user_id: int) -> Optional[str]:
        """
        Get current active token hash for user.

        Args:
            user_id: User ID

        Returns:
            Token hash if session exists, None otherwise
        """
        if not self._use_redis():
            return None

        try:
            session_key = _get_session_key(user_id)
            token_hash = await AsyncRedisOps.get(session_key)
            return token_hash
        except REDIS_ERRORS as e:
            logger.error(
                "[Session] Error getting session token for user %s: %s",
                user_id,
                e,
                exc_info=True,
            )
            return None

    async def delete_session(self, user_id: int, token: Optional[str] = None) -> bool:
        """
        Remove session for user (on logout).

        Args:
            user_id: User ID
            token: Optional token to remove (for multiple sessions mode). If None, removes all sessions.

        Returns:
            True if deleted successfully, False otherwise
        """
        token_hint = _hash_token(token)[:8] if token else "all"
        logger.debug("[Session] delete_session called: user=%s, token=%s...", user_id, token_hint)

        if not self._use_redis():
            logger.info(
                "[Session] Redis unavailable, skipping session deletion for user %s",
                user_id,
            )
            return False

        try:
            redis = get_async_redis()
            if not redis:
                logger.info(
                    "[Session] Redis connection failed for delete_session: user=%s",
                    user_id,
                )
                return False

            # Check multiple sessions mode first (default mode)
            session_set_key = _get_session_set_key(user_id)
            if await redis.exists(session_set_key):
                existing_count = await redis.scard(session_set_key)
                logger.debug(
                    "[Session] delete_session: user=%s, existing_sessions=%s",
                    user_id,
                    existing_count,
                )

                if token:
                    # Remove specific token from set
                    token_hash = _hash_token(token)
                    # Find and remove the entry containing this token hash
                    all_sessions = await redis.smembers(session_set_key)
                    removed = False
                    for session_entry in all_sessions:
                        _, entry_device_hash, entry_token_hash = self._parse_session_entry(session_entry)
                        if entry_token_hash == token_hash:
                            await redis.srem(session_set_key, session_entry)
                            removed = True
                            token_preview = token_hash[:8]
                            entry_device_preview = entry_device_hash[:8] if entry_device_hash else "none"
                            logger.info(
                                "[Session] Removed specific token: user=%s, token=%s..., device=%s...",
                                user_id,
                                token_preview,
                                entry_device_preview,
                            )
                            break
                    if not removed:
                        token_preview = token_hash[:8]
                        logger.info(
                            "[Session] Token not found in session set: user=%s, token=%s...",
                            user_id,
                            token_preview,
                        )
                    return removed
                # Remove entire set
                await redis.delete(session_set_key)
                logger.info(
                    "[Session] Deleted entire session set: user=%s, count_was=%s",
                    user_id,
                    existing_count,
                )
                return True

            logger.info(
                "[Session] No session set found for user %s (may have expired)",
                user_id,
            )

            # Single session mode (legacy)
            session_key = _get_session_key(user_id)
            success = await AsyncRedisOps.delete(session_key)

            if success:
                logger.debug("[Session] Deleted session for user %s", user_id)
            else:
                logger.debug(
                    "[Session] Session not found for user %s (may have expired)",
                    user_id,
                )

            return success
        except REDIS_ERRORS as e:
            logger.error(
                "[Session] Error deleting session for user %s: %s",
                user_id,
                e,
                exc_info=True,
            )
            return False

    async def list_access_session_devices(self, user_id: int) -> Optional[list[dict[str, str]]]:
        """
        Return live access-session device rows, or None when Redis is down.

        Each row has ``device_hash`` and ``created_at`` (UTC ISO from the
        session timestamp).
        """
        if not self._use_redis():
            return None

        try:
            redis = get_async_redis()
            if not redis:
                return None

            session_set_key = _get_session_set_key(user_id)
            if not await redis.exists(session_set_key):
                return []

            rows: list[dict[str, str]] = []
            for session_entry in await redis.smembers(session_set_key):
                timestamp, device_hash, _token_hash = self._parse_session_entry(session_entry)
                created_at = datetime.fromtimestamp(timestamp, tz=UTC).isoformat() if timestamp else ""
                rows.append({"device_hash": device_hash, "created_at": created_at})
            return rows
        except REDIS_ERRORS as list_error:
            logger.error(
                "[Session] Error listing access-session devices for user %s: %s",
                user_id,
                list_error,
                exc_info=True,
            )
            return None

    async def invalidate_sessions_for_device(
        self,
        user_id: int,
        device_hash: str,
        ip_address: Optional[str] = None,
        reason: str = "device_kick",
    ) -> int:
        """Remove access sessions for one device and notify those tokens."""
        if not device_hash or not self._use_redis():
            return 0

        try:
            redis = get_async_redis()
            if not redis:
                return 0

            session_set_key = _get_session_set_key(user_id)
            if not await redis.exists(session_set_key):
                return 0

            removed = 0
            for session_entry in await redis.smembers(session_set_key):
                _timestamp, entry_device_hash, entry_token_hash = self._parse_session_entry(session_entry)
                if entry_device_hash != device_hash:
                    continue
                if entry_token_hash:
                    await self.notify_invalidation(
                        user_id,
                        entry_token_hash,
                        ip_address=ip_address,
                        reason=reason,
                    )
                await redis.srem(session_set_key, session_entry)
                removed += 1
            if removed:
                await self.mark_device_evicted(user_id, device_hash, reason=reason)
            return removed
        except REDIS_ERRORS as kick_error:
            logger.error(
                "[Session] Error invalidating sessions for user %s device %s: %s",
                user_id,
                device_hash[:8],
                kick_error,
                exc_info=True,
            )
            return 0

    async def is_session_valid(self, user_id: int, token: str) -> bool:
        """
        Check if token matches active session.

        Supports both single session mode and multiple concurrent sessions mode.

        Args:
            user_id: User ID
            token: JWT token string

        Returns:
            True if session is valid, False otherwise
        """
        token_hash = _hash_token(token)

        if not self._use_redis():
            logger.error(
                "[Session] Redis unavailable, denying authentication: user=%s",
                user_id,
            )
            return False

        try:
            redis = get_async_redis()
            if not redis:
                logger.error(
                    "[Session] Redis connection failed, denying authentication: user=%s",
                    user_id,
                )
                return False

            # Check multiple sessions mode first (default mode)
            session_set_key = _get_session_set_key(user_id)
            if await redis.exists(session_set_key):
                # Multiple sessions mode: Check if token hash is in any session entry
                # Sessions are stored as timestamp:device_hash:token_hash
                all_sessions = await redis.smembers(session_set_key)
                session_count = len(all_sessions)

                for session_entry in all_sessions:
                    entry_token_hash = self._parse_session_entry(session_entry)[2]
                    if entry_token_hash == token_hash:
                        # Extend session TTL on successful validation (sliding expiration)
                        await redis.expire(session_set_key, SESSION_TTL_SECONDS)
                        return True

                # Token not found in any session
                token_preview = token_hash[:8]
                logger.info(
                    "[Session] Session INVALID: user=%s, token=%s... not found in %s session(s)",
                    user_id,
                    token_preview,
                    session_count,
                )
                return False
            logger.info(
                "[Session] No session set exists for user %s, checking legacy mode...",
                user_id,
            )

            # Check single session mode (legacy)
            session_key = _get_session_key(user_id)
            stored_hash = await AsyncRedisOps.get(session_key)

            if stored_hash is None:
                # Session doesn't exist (expired or invalidated)
                logger.info(
                    "[Session] Session INVALID: user=%s, no session found (expired or never created)",
                    user_id,
                )
                return False

            is_valid = stored_hash == token_hash
            if is_valid:
                # Extend session TTL on successful validation (sliding expiration)
                await redis.expire(session_key, SESSION_TTL_SECONDS)
            else:
                logger.info(
                    "[Session] Session INVALID (legacy mode): user=%s, token mismatch",
                    user_id,
                )

            return is_valid
        except REDIS_ERRORS as e:
            logger.error(
                "[Session] Error validating session for user %s: %s",
                user_id,
                e,
                exc_info=True,
            )
            logger.warning(
                "[Session] Fail-closed: denying authentication due to Redis error: user=%s",
                user_id,
            )
            return False

    async def invalidate_user_sessions(
        self,
        user_id: int,
        old_token_hash: Optional[str] = None,
        ip_address: Optional[str] = None,
        allow_multiple: bool = False,
        reason: str = "security",
    ) -> bool:
        """
        Drop every access session and refresh token for this user.

        Used by password changes, classroom archive, VPN geo, and SSO
        replacement. Each device is fenced first so an in-flight /refresh
        cannot mint a new session after the access set is deleted.
        A later login on one browser clears only that browser's fence.

        Args:
            user_id: User ID
            old_token_hash: Legacy single-session token hash for the notice
            ip_address: IP recorded on the kick notice
            allow_multiple: If True, skip invalidating prior sessions
            reason: Audit and session-status reason (not the device-cap FIFO)

        Returns:
            True if invalidated successfully, False otherwise
        """
        if allow_multiple:
            logger.debug(
                "[Session] Multiple sessions allowed for user %s, skipping invalidation",
                user_id,
            )
            return True

        if not self._use_redis():
            logger.debug(
                "[Session] Redis unavailable, skipping session invalidation for user %s",
                user_id,
            )
            return False

        try:
            redis = get_async_redis()
            if not redis:
                return False

            session_set_key = _get_session_set_key(user_id)
            if await redis.exists(session_set_key):
                all_sessions = await redis.smembers(session_set_key)
                fenced_devices: set[str] = set()
                for session_entry in all_sessions:
                    _, device_hash, actual_token_hash = self._parse_session_entry(session_entry)
                    if actual_token_hash:
                        await self.notify_invalidation(
                            user_id,
                            actual_token_hash,
                            ip_address=ip_address,
                            reason=reason,
                        )
                    if device_hash and device_hash not in fenced_devices:
                        fenced_devices.add(device_hash)
                        await self.mark_device_evicted(user_id, device_hash, reason=reason)
                await redis.delete(session_set_key)
                logger.info(
                    "[Session] Invalidated %s sessions for user %s (multiple sessions mode)",
                    len(all_sessions),
                    user_id,
                )
            else:
                session_key = _get_session_key(user_id)
                old_hash = await AsyncRedisOps.get(session_key)
                if old_hash:
                    if old_token_hash is None:
                        old_token_hash = old_hash
                    if old_token_hash:
                        await self.notify_invalidation(
                            user_id,
                            old_token_hash,
                            ip_address=ip_address,
                            reason=reason,
                        )
                    await AsyncRedisOps.delete(session_key)
                    logger.info(
                        "[Session] Invalidated session for user %s (old token hash: %s...)",
                        user_id,
                        old_hash[:16],
                    )
                else:
                    logger.debug("[Session] No existing session to invalidate for user %s", user_id)

            await get_refresh_token_manager().revoke_all_refresh_tokens(user_id, reason=reason)
            return True
        except REDIS_ERRORS as e:
            logger.error(
                "[Session] Error invalidating sessions for user %s: %s",
                user_id,
                e,
                exc_info=True,
            )
            return False

    async def notify_invalidation(
        self,
        user_id: int,
        old_token_hash: str,
        ip_address: Optional[str] = None,
        reason: str = "max_devices_exceeded",
    ) -> bool:
        """
        Store notification that session was invalidated.

        Args:
            user_id: User ID
            old_token_hash: Hash of invalidated token
            ip_address: IP address of new login or kick
            reason: Why the session ended (max devices vs manual kick)

        Returns:
            True if notification stored successfully, False otherwise
        """
        if not self._use_redis():
            return False

        try:
            notification_key = _get_invalidation_notification_key(user_id, old_token_hash)
            notification_data = {
                "timestamp": datetime.now(tz=UTC).isoformat(),
                "ip_address": ip_address or "unknown",
                "reason": reason,
            }

            success = await AsyncRedisOps.set_with_ttl(
                notification_key,
                json.dumps(notification_data),
                SESSION_TTL_SECONDS,
            )

            if success:
                logger.debug("[Session] Created invalidation notification for user %s", user_id)

            return success
        except REDIS_ERRORS as e:
            logger.error(
                "[Session] Error creating invalidation notification: %s",
                e,
                exc_info=True,
            )
            return False

    async def _apply_evicted_sessions(self, user_id: int, evicted_entries: object) -> int:
        """Notify kicked access sessions and revoke the same device refresh tokens."""
        entries = _as_session_entry_list(evicted_entries)
        if not entries:
            return 0

        refresh_manager = get_refresh_token_manager()
        for evicted_entry in entries:
            _, evicted_device_hash, evicted_token_hash = self._parse_session_entry(evicted_entry)
            if evicted_token_hash:
                await self.notify_invalidation(user_id, evicted_token_hash, reason=FIFO_KICK_REASON)
            if evicted_device_hash:
                await self.mark_device_evicted(user_id, evicted_device_hash, reason=FIFO_KICK_REASON)
                await refresh_manager.revoke_refresh_tokens_for_device(user_id, evicted_device_hash)

        logger.info(
            "[Session] Evicted %s oldest session(s) for user %s (limit: %s)",
            len(entries),
            user_id,
            MAX_CONCURRENT_SESSIONS,
        )
        return len(entries)

    def _evicted_device_key(self, user_id: int, device_hash: str) -> str:
        """Redis key that fences a kicked device until the next login."""
        return _keys.SESSION_EVICTED_DEVICE.format(user_id=user_id, device_hash=device_hash)

    async def mark_device_evicted(
        self,
        user_id: int,
        device_hash: str,
        reason: str = FIFO_KICK_REASON,
    ) -> bool:
        """Fence a device so /refresh cannot rotate back in after a kick.

        The fence covers both refresh and the longer school resume lifetime.
        """
        if not device_hash or not self._use_redis():
            return False
        try:
            return await AsyncRedisOps.set_with_ttl(
                self._evicted_device_key(user_id, device_hash),
                reason,
                DEVICE_FENCE_TTL_SECONDS,
            )
        except REDIS_ERRORS as fence_error:
            logger.error(
                "[Session] Error marking evicted device: user=%s, error=%s",
                user_id,
                fence_error,
                exc_info=True,
            )
            return False

    async def get_device_eviction_reason(self, user_id: int, device_hash: str) -> Optional[str]:
        """Return the kick reason if this device is fenced, else None."""
        if not device_hash or not self._use_redis():
            return None
        try:
            raw = await AsyncRedisOps.get(self._evicted_device_key(user_id, device_hash))
        except REDIS_ERRORS as fence_error:
            logger.error(
                "[Session] Error reading evicted-device fence: user=%s, error=%s",
                user_id,
                fence_error,
                exc_info=True,
            )
            return None
        if not raw:
            return None
        reason = redis_decode_required(raw).strip()
        if reason in {"1", "true", ""}:
            return FIFO_KICK_REASON
        return reason

    async def is_device_evicted(self, user_id: int, device_hash: str) -> bool:
        """True when FIFO or a manual kick has fenced this device."""
        reason = await self.get_device_eviction_reason(user_id, device_hash)
        return reason is not None

    async def check_invalidation_notification(self, user_id: int, token_hash: str) -> Optional[Dict[str, Any]]:
        """
        Check if notification exists for token.

        Args:
            user_id: User ID
            token_hash: Hash of token to check

        Returns:
            Notification data if exists, None otherwise
        """
        if not self._use_redis():
            return None

        try:
            notification_key = _get_invalidation_notification_key(user_id, token_hash)
            notification_json = await AsyncRedisOps.get(notification_key)

            if notification_json:
                return json.loads(notification_json)

            return None
        except REDIS_ERRORS as e:
            logger.error(
                "[Session] Error checking invalidation notification: %s",
                e,
                exc_info=True,
            )
            return None

    async def clear_invalidation_notification(self, user_id: int, token_hash: str) -> bool:
        """
        Remove notification after user acknowledges.

        Args:
            user_id: User ID
            token_hash: Hash of token

        Returns:
            True if cleared successfully, False otherwise
        """
        if not self._use_redis():
            return False

        try:
            notification_key = _get_invalidation_notification_key(user_id, token_hash)
            success = await AsyncRedisOps.delete(notification_key)

            if success:
                logger.debug("[Session] Cleared invalidation notification for user %s", user_id)

            return success
        except REDIS_ERRORS as e:
            logger.error(
                "[Session] Error clearing invalidation notification: %s",
                e,
                exc_info=True,
            )
            return False


# ============================================================================
# Refresh Token Storage
# ============================================================================


class RefreshTokenManager:
    """
    Redis-based refresh token manager with device binding and audit logging.

    Key Schema:
    - refresh:{user_id}:{token_hash} -> JSON{created_at, ip_address, user_agent, device_hash}
    - refresh:user:{user_id} -> SET of token_hashes (for revoke-all)
    - refresh:lookup:{token_hash} -> user_id (reverse lookup for refresh without access token)
    - refresh:reuse:{token_hash} -> user_id (revoked token marker for reuse detection)

    All tokens auto-expire via Redis TTL.
    """

    def __init__(self):
        """Initialize refresh token manager."""

    def _use_redis(self) -> bool:
        """Check if Redis should be used."""
        return is_redis_available()

    def _get_token_key(self, user_id: int, token_hash: bytes | str) -> str:
        """Get token key."""
        return _keys.REFRESH_TOKEN.format(user_id=user_id, token_hash=redis_decode_required(token_hash))

    def _get_user_tokens_key(self, user_id: int) -> str:
        """Get user tokens key."""
        return _keys.REFRESH_USER_SET.format(user_id=user_id)

    def _get_lookup_key(self, token_hash: bytes | str) -> str:
        """Get lookup key."""
        return _keys.REFRESH_LOOKUP.format(token_hash=redis_decode_required(token_hash))

    def _get_reuse_marker_key(self, token_hash: bytes | str) -> str:
        """Redis key marking a revoked refresh token (reuse detection)."""
        return _keys.REFRESH_REUSE_MARKER.format(token_hash=redis_decode_required(token_hash))

    async def _handle_refresh_token_reuse(self, user_id: int) -> None:
        """Revoke all sessions when a rotated refresh token is presented again."""
        logger.warning("[TokenAudit] Refresh token reuse detected: user=%s", user_id)
        await get_session_manager().delete_session(user_id, token=None)
        await self.revoke_all_refresh_tokens(user_id, reason="refresh_token_reuse")
        await revoke_course_sessions_for_user(user_id)

    async def find_user_id_from_token(self, token_hash: str) -> Optional[int]:
        """
        Find user_id from refresh token hash (reverse lookup).

        This allows the refresh endpoint to work without the access token cookie.

        Args:
            token_hash: SHA256 hash of the refresh token

        Returns:
            User ID if found, None otherwise
        """
        if not self._use_redis():
            return None

        try:
            lookup_key = self._get_lookup_key(token_hash)
            user_id_str = await AsyncRedisOps.get(lookup_key)
            if user_id_str:
                return int(user_id_str)
            return None
        except REDIS_ERRORS as e:
            logger.error(
                "[RefreshToken] Error finding user_id from token hash: %s",
                e,
                exc_info=True,
            )
            return None

    async def _revoke_existing_device_tokens(
        self,
        user_id: int,
        device_hash: str,
        reason: str = "device_relogin",
    ) -> int:
        """
        Revoke any existing refresh tokens for the same device.

        This prevents token accumulation when a user logs in multiple times
        from the same device. Each device should only have one active refresh token.

        Args:
            user_id: User ID
            device_hash: Device fingerprint hash
            reason: Audit reason passed to revoke_refresh_token

        Returns:
            Number of tokens revoked
        """
        if not self._use_redis():
            return 0

        try:
            redis = get_async_redis()
            if not redis:
                return 0

            user_tokens_key = self._get_user_tokens_key(user_id)
            token_hashes = await redis.smembers(user_tokens_key)

            revoked = 0
            for existing_token_hash in token_hashes:
                token_key = self._get_token_key(user_id, existing_token_hash)
                token_json = await AsyncRedisOps.get(token_key)
                if token_json:
                    try:
                        token_data = json.loads(token_json)
                        if token_data.get("device_hash") == device_hash:
                            # Same device - revoke old token
                            await self.revoke_refresh_token(user_id, existing_token_hash, reason=reason)
                            revoked += 1
                    except json.JSONDecodeError:
                        pass

            if revoked > 0:
                logger.debug(
                    "[TokenAudit] Revoked %s old token(s) for device relogin: user=%s",
                    revoked,
                    user_id,
                )

            return revoked

        except REDIS_ERRORS as e:
            logger.error(
                "[RefreshToken] Error revoking device tokens for user %s: %s",
                user_id,
                e,
                exc_info=True,
            )
            return 0

    async def revoke_refresh_tokens_for_device(
        self,
        user_id: int,
        device_hash: str,
        reason: str = "max_devices_exceeded",
    ) -> int:
        """Revoke refresh tokens bound to one device (kick-off or account UI)."""
        if not device_hash:
            return 0
        return await self._revoke_existing_device_tokens(
            user_id,
            device_hash,
            reason=reason,
        )

    async def store_refresh_token(
        self,
        user_id: int,
        token_hash: str,
        ip_address: str,
        user_agent: str,
        device_hash: str,
        *,
        reject_if_evicted: bool = False,
    ) -> bool:
        """
        Store a refresh token with device binding.

        Args:
            user_id: User ID
            token_hash: SHA256 hash of the refresh token
            ip_address: Client IP address
            user_agent: Client User-Agent header
            device_hash: Device fingerprint hash

        Returns:
            True if stored successfully, False otherwise
        """
        if not self._use_redis():
            logger.warning("[RefreshToken] Redis unavailable, cannot store refresh token")
            return False

        if reject_if_evicted and device_hash:
            if await get_session_manager().is_device_evicted(user_id, device_hash):
                logger.info(
                    "[RefreshToken] store blocked (device kicked): user=%s, device=%s...",
                    user_id,
                    device_hash[:8],
                )
                return False

        try:
            redis = get_async_redis()
            if not redis:
                return False

            # Revoke any existing tokens from the same device first
            # This prevents token accumulation from repeated logins on the same device
            await self._revoke_existing_device_tokens(user_id, device_hash)

            token_key = self._get_token_key(user_id, token_hash)
            user_tokens_key = self._get_user_tokens_key(user_id)

            # Token data with device binding
            token_data = {
                "created_at": datetime.now(tz=UTC).isoformat(),
                "ip_address": ip_address,
                "user_agent": user_agent[:200],  # Truncate to prevent bloat
                "device_hash": device_hash,
            }

            # Store token with TTL
            await AsyncRedisOps.set_with_ttl(token_key, json.dumps(token_data), REFRESH_TOKEN_TTL_SECONDS)

            # Add to user's token set (for revoke-all)
            await redis.sadd(user_tokens_key, token_hash)
            await redis.expire(user_tokens_key, REFRESH_TOKEN_TTL_SECONDS)

            # Store reverse lookup: token_hash -> user_id (for refresh without access token)
            lookup_key = self._get_lookup_key(token_hash)
            await AsyncRedisOps.set_with_ttl(lookup_key, str(user_id), REFRESH_TOKEN_TTL_SECONDS)

            # Enforce max concurrent sessions limit on refresh tokens
            await self.enforce_max_tokens(user_id, protect_token_hash=token_hash)

            logger.info(
                "[TokenAudit] Refresh token created: user=%s, ip=%s, device=%s",
                user_id,
                ip_address,
                device_hash,
            )
            return True

        except REDIS_ERRORS as e:
            logger.error(
                "[RefreshToken] Error storing refresh token for user %s: %s",
                user_id,
                e,
                exc_info=True,
            )
            return False

    async def validate_refresh_token(
        self,
        user_id: int,
        token_hash: str,
        current_device_hash: Optional[str] = None,
        strict_device_check: bool = True,
        current_user_agent: str = "",
    ) -> tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        """
        Validate a refresh token and check device binding.

        Args:
            user_id: User ID
            token_hash: SHA256 hash of the refresh token
        current_device_hash: Current device fingerprint (for device binding check)
        strict_device_check: If True, reject on device mismatch. If False, log warning only.
        current_user_agent: Request User-Agent; used when the hash drifted but the browser did not.

        Returns:
            Tuple of (is_valid, token_data, error_message)
        """
        token_preview = token_hash[:8]
        current_device_preview = current_device_hash[:8] if current_device_hash else "none"
        logger.info(
            "[RefreshToken] validate_refresh_token called: user=%s, token=%s..., current_device=%s..., strict=%s",
            user_id,
            token_preview,
            current_device_preview,
            strict_device_check,
        )

        if not self._use_redis():
            logger.info("[RefreshToken] Redis unavailable, cannot validate refresh token")
            return False, None, "Redis unavailable"

        try:
            token_key = self._get_token_key(user_id, token_hash)
            token_json = await AsyncRedisOps.get(token_key)

            if not token_json:
                reuse_key = self._get_reuse_marker_key(token_hash)
                reuse_user_raw = await AsyncRedisOps.get(reuse_key)
                if reuse_user_raw:
                    try:
                        reuse_user_id = int(reuse_user_raw)
                    except ValueError:
                        reuse_user_id = user_id
                    await self._handle_refresh_token_reuse(reuse_user_id)
                    return False, None, "Session invalidated due to token reuse"
                token_preview = token_hash[:8]
                logger.info(
                    "[RefreshToken] INVALID - token not found in Redis: user=%s, token=%s...",
                    user_id,
                    token_preview,
                )
                return False, None, "Invalid or expired refresh token"

            token_data = json.loads(token_json)
            stored_device_hash = token_data.get("device_hash", "")
            created_at = token_data.get("created_at", "unknown")
            ip_address = token_data.get("ip_address", "unknown")

            stored_device_preview = stored_device_hash[:8] if stored_device_hash else "none"
            logger.info(
                "[RefreshToken] Token found: user=%s, stored_device=%s..., created=%s, ip=%s",
                user_id,
                stored_device_preview,
                created_at,
                ip_address,
            )

            # Check device binding
            if current_device_hash and strict_device_check:
                stored_user_agent = str(token_data.get("user_agent") or "")
                if not device_binding_matches(
                    stored_device_hash,
                    current_device_hash,
                    stored_user_agent,
                    current_user_agent,
                ):
                    logger.info(
                        "[RefreshToken] DEVICE MISMATCH: user=%s, stored_device=%s, current_device=%s",
                        user_id,
                        stored_device_hash,
                        current_device_hash,
                    )
                    return False, token_data, "Device mismatch"
                if stored_device_hash and stored_device_hash != current_device_hash:
                    logger.info(
                        "[RefreshToken] Device hash drifted, UA matched: user=%s",
                        user_id,
                    )
                if not stored_device_hash:
                    logger.info(
                        "[RefreshToken] No stored device hash, skipping device check: user=%s",
                        user_id,
                    )

            token_preview = token_hash[:8]
            logger.info("[RefreshToken] VALID: user=%s, token=%s...", user_id, token_preview)
            return True, token_data, None

        except REDIS_ERRORS as e:
            logger.error(
                "[RefreshToken] Error validating refresh token for user %s: %s",
                user_id,
                e,
                exc_info=True,
            )
            return False, None, "Validation error"

    async def revoke_refresh_token(self, user_id: int, token_hash: bytes | str, reason: str = "logout") -> bool:
        """
        Revoke a single refresh token.

        Args:
            user_id: User ID
            token_hash: SHA256 hash of the refresh token
            reason: Audit reason. Only ``rotation`` writes a reuse marker.

        Returns:
            True if revoked successfully, False otherwise
        """
        if not self._use_redis():
            return False

        try:
            redis = get_async_redis()
            if not redis:
                return False

            token_key = self._get_token_key(user_id, token_hash)
            user_tokens_key = self._get_user_tokens_key(user_id)
            lookup_key = self._get_lookup_key(token_hash)
            reuse_key = self._get_reuse_marker_key(token_hash)

            # Reuse markers are only for rotation. Kick / logout / same-device
            # relogin must not look like theft: presenting that revoked token
            # used to revoke every remaining session, including the new login.
            if reason == "rotation":
                await AsyncRedisOps.set_with_ttl(reuse_key, str(user_id), _keys.TTL_REFRESH_TOKEN)

            # Delete the token
            deleted = await AsyncRedisOps.delete(token_key)

            # Remove from user's token set
            await redis.srem(user_tokens_key, token_hash)

            # Delete reverse lookup
            await AsyncRedisOps.delete(lookup_key)

            if deleted:
                logger.info("[TokenAudit] Token revoked: user=%s, reason=%s", user_id, reason)

            return deleted

        except REDIS_ERRORS as e:
            logger.error(
                "[RefreshToken] Error revoking refresh token for user %s: %s",
                user_id,
                e,
                exc_info=True,
            )
            return False

    async def revoke_all_refresh_tokens(self, user_id: int, reason: str = "security") -> int:
        """
        Revoke all refresh tokens for a user.

        Args:
            user_id: User ID
            reason: Reason for revocation (for audit logging)

        Returns:
            Number of tokens revoked
        """
        if not self._use_redis():
            return 0

        try:
            redis = get_async_redis()
            if not redis:
                return 0

            user_tokens_key = self._get_user_tokens_key(user_id)

            # Get all token hashes for user
            token_hashes = await redis.smembers(user_tokens_key)

            if not token_hashes:
                logger.debug("[RefreshToken] No refresh tokens to revoke for user %s", user_id)
                return 0

            # Delete each token and its reverse lookup
            count = 0
            for token_hash in token_hashes:
                token_key = self._get_token_key(user_id, token_hash)
                lookup_key = self._get_lookup_key(token_hash)
                if await AsyncRedisOps.delete(token_key):
                    count += 1
                # Also delete reverse lookup
                await AsyncRedisOps.delete(lookup_key)

            # Delete the user's token set
            await redis.delete(user_tokens_key)

            logger.info(
                "[TokenAudit] All tokens revoked: user=%s, count=%s, reason=%s",
                user_id,
                count,
                reason,
            )
            return count

        except REDIS_ERRORS as e:
            logger.error(
                "[RefreshToken] Error revoking all refresh tokens for user %s: %s",
                user_id,
                e,
                exc_info=True,
            )
            return 0

    async def get_user_token_count(self, user_id: int) -> int:
        """Get the number of active refresh tokens for a user."""
        if not self._use_redis():
            return 0

        try:
            redis = get_async_redis()
            if not redis:
                return 0

            user_tokens_key = self._get_user_tokens_key(user_id)
            return await redis.scard(user_tokens_key)

        except REDIS_ERRORS as e:
            logger.error(
                "[RefreshToken] Error counting tokens for user %s: %s",
                user_id,
                e,
                exc_info=True,
            )
            return 0

    async def list_refresh_records(self, user_id: int) -> Optional[list[dict[str, str]]]:
        """
        Return refresh-token metadata rows, or None when Redis is down.

        Each row has token_hash, created_at, ip_address, user_agent, device_hash.
        """
        if not self._use_redis():
            return None

        try:
            redis = get_async_redis()
            if not redis:
                return None

            user_tokens_key = self._get_user_tokens_key(user_id)
            token_hashes = await redis.smembers(user_tokens_key)
            records: list[dict[str, str]] = []
            for existing_token_hash in token_hashes:
                token_key = self._get_token_key(user_id, existing_token_hash)
                token_json = await AsyncRedisOps.get(token_key)
                if not token_json:
                    continue
                try:
                    token_data = json.loads(token_json)
                except json.JSONDecodeError:
                    continue
                if not isinstance(token_data, dict):
                    continue
                records.append(
                    {
                        "token_hash": redis_decode_required(existing_token_hash),
                        "created_at": str(token_data.get("created_at") or ""),
                        "ip_address": str(token_data.get("ip_address") or ""),
                        "user_agent": str(token_data.get("user_agent") or ""),
                        "device_hash": str(token_data.get("device_hash") or ""),
                    }
                )
            return records
        except REDIS_ERRORS as list_error:
            logger.error(
                "[RefreshToken] Error listing tokens for user %s: %s",
                user_id,
                list_error,
                exc_info=True,
            )
            return None

    async def enforce_max_tokens(self, user_id: int, protect_token_hash: str = "") -> int:
        """
        Enforce MAX_CONCURRENT_SESSIONS limit on refresh tokens.

        If user has more refresh tokens than allowed, revoke the oldest ones.
        ``protect_token_hash`` is never revoked so a new device login keeps its token.

        Args:
            user_id: User ID
            protect_token_hash: Refresh token hash that must stay (the new login)

        Returns:
            Number of tokens revoked
        """
        if not self._use_redis():
            return 0

        try:
            redis = get_async_redis()
            if not redis:
                return 0

            user_tokens_key = self._get_user_tokens_key(user_id)
            token_count = await redis.scard(user_tokens_key)

            if token_count <= MAX_CONCURRENT_SESSIONS:
                return 0

            # Surplus refresh tokens are orphans. The device that loses its
            # slot is chosen by the access-session FIFO in store_session.
            token_hashes = await redis.smembers(user_tokens_key)
            tokens_with_time = []
            protected = redis_decode_required(protect_token_hash) if protect_token_hash else ""

            for token_hash in token_hashes:
                token_key = self._get_token_key(user_id, token_hash)
                token_json = await AsyncRedisOps.get(token_key)
                if token_json:
                    try:
                        token_data = json.loads(token_json)
                        created_at = token_data.get("created_at", "")
                        tokens_with_time.append((token_hash, created_at))
                    except json.JSONDecodeError:
                        tokens_with_time.append((token_hash, ""))
                else:
                    await redis.srem(user_tokens_key, token_hash)

            decoded_tokens = [
                (redis_decode_required(token_hash), created_at) for token_hash, created_at in tokens_with_time
            ]
            to_revoke = select_oldest_refresh_hashes_to_revoke(
                decoded_tokens,
                protected,
                MAX_CONCURRENT_SESSIONS,
            )
            revoked = 0

            for token_hash in to_revoke:
                if await self.revoke_refresh_token(user_id, token_hash, reason="max_devices_exceeded"):
                    revoked += 1

            if revoked > 0:
                logger.info(
                    "[TokenAudit] Enforced max tokens: user=%s, revoked=%s, limit=%s",
                    user_id,
                    revoked,
                    MAX_CONCURRENT_SESSIONS,
                )

            return revoked

        except REDIS_ERRORS as e:
            logger.error(
                "[RefreshToken] Error enforcing max tokens for user %s: %s",
                user_id,
                e,
                exc_info=True,
            )
            return 0

    async def rotate_refresh_token(
        self,
        user_id: int,
        old_token_hash: str,
        new_token_hash: str,
        ip_address: str,
        user_agent: str,
        device_hash: str,
        *,
        reject_if_evicted: bool = False,
    ) -> bool:
        """
        Rotate a refresh token (revoke old, create new).

        This is called after a successful token refresh to issue a new refresh token.
        Helps detect token theft (if old token is reused, it won't exist).

        Args:
            user_id: User ID
            old_token_hash: Hash of the old refresh token (to revoke)
            new_token_hash: Hash of the new refresh token
            ip_address: Client IP address
            user_agent: Client User-Agent header
            device_hash: Device fingerprint hash

        Returns:
            True if rotation successful, False otherwise
        """
        if reject_if_evicted and device_hash:
            if await get_session_manager().is_device_evicted(user_id, device_hash):
                logger.info(
                    "[RefreshToken] rotate blocked (device kicked): user=%s, device=%s...",
                    user_id,
                    device_hash[:8],
                )
                return False

        # First revoke the old token
        await self.revoke_refresh_token(user_id, old_token_hash, reason="rotation")

        # Then store the new token
        return await self.store_refresh_token(
            user_id=user_id,
            token_hash=new_token_hash,
            ip_address=ip_address,
            user_agent=user_agent,
            device_hash=device_hash,
            reject_if_evicted=reject_if_evicted,
        )


# Global instances
class _SessionManagerState:
    """Process-wide Redis session manager singleton holder."""

    session_manager: Optional["RedisSessionManager"] = None
    refresh_token_manager: Optional["RefreshTokenManager"] = None


def get_session_manager() -> RedisSessionManager:
    """Get global session manager instance."""
    if _SessionManagerState.session_manager is None:
        _SessionManagerState.session_manager = RedisSessionManager()
    return _SessionManagerState.session_manager


def get_refresh_token_manager() -> RefreshTokenManager:
    """Get global refresh token manager instance."""
    if _SessionManagerState.refresh_token_manager is None:
        _SessionManagerState.refresh_token_manager = RefreshTokenManager()
    return _SessionManagerState.refresh_token_manager
