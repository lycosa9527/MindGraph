"""
Redis cache for the feature org/user access map (shared across workers).

Database remains source of truth. Reads try Redis first; on miss, load Postgres
and populate Redis. Admin writes refresh Redis from the in-memory payload after
commit (no stale reads). TTL is a safety net if invalidation is missed.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import json
import logging
from typing import Dict, Optional

from models.domain.feature_org_access import FeatureOrgAccessEntry
from services.redis import keys as _keys
from services.redis.redis_async_client import get_async_redis
from services.redis.redis_client import is_redis_available
from services.utils.error_types import REDIS_ERRORS

logger = logging.getLogger(__name__)

CACHE_KEY = _keys.FEATURE_ORG_ACCESS
CACHE_TTL_SECONDS = _keys.TTL_FEATURE_ACCESS


def _deserialize(text: str) -> Optional[Dict[str, FeatureOrgAccessEntry]]:
    """Deserialize."""
    try:
        raw = json.loads(text)
        if not isinstance(raw, dict):
            return None
        out: Dict[str, FeatureOrgAccessEntry] = {}
        for key, value in raw.items():
            if not isinstance(key, str):
                continue
            if not isinstance(value, dict):
                continue
            out[key] = FeatureOrgAccessEntry.model_validate(value)
        return out
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        logger.warning("Invalid feature org access cache JSON: %s", exc)
        return None


async def get_cached_map() -> Optional[Dict[str, FeatureOrgAccessEntry]]:
    """
    Return the cached map if present and valid.

    Returns None on miss, Redis unavailable, or corrupt payload (key deleted).
    """
    if not is_redis_available():
        return None
    redis = get_async_redis()
    if not redis:
        return None
    try:
        text = await redis.get(CACHE_KEY)
    except REDIS_ERRORS as exc:
        logger.debug("Feature access cache read failed: %s", exc)
        return None
    if text is None:
        return None
    if isinstance(text, bytes):
        text = text.decode("utf-8")
    result = _deserialize(text)
    if result is None:
        try:
            await redis.delete(CACHE_KEY)
        except REDIS_ERRORS:
            pass
        return None
    return result


async def set_cached_map(data: Dict[str, FeatureOrgAccessEntry], *, only_if_absent: bool = False) -> bool:
    """Store the map in Redis with TTL; True when the value was written.

    Cache-aside readers pass ``only_if_absent`` so a map read before an admin
    commit cannot overwrite the map that admin write stored afterwards.
    """
    if not is_redis_available():
        return False
    redis = get_async_redis()
    if not redis:
        return False
    try:
        payload = {k: v.model_dump() for k, v in data.items()}
        text = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return bool(await redis.set(CACHE_KEY, text, ex=CACHE_TTL_SECONDS, nx=only_if_absent))
    except (TypeError, ValueError) as exc:
        logger.warning("Failed to serialize feature org access cache: %s", exc)
    except REDIS_ERRORS as exc:
        logger.debug("Feature access cache write failed: %s", exc)
    return False


async def invalidate_cached_map() -> None:
    """Delete cache key (e.g. after manual DB repair outside the app)."""
    if not is_redis_available():
        return
    redis = get_async_redis()
    if not redis:
        return
    try:
        await redis.delete(CACHE_KEY)
    except REDIS_ERRORS as exc:
        logger.debug("Feature access cache invalidate failed: %s", exc)
