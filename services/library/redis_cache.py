"""
Redis Cache for Library Service
================================

Provides Redis-backed caching for library operations to reduce database load
and improve performance in multi-server deployments.

Uses cache-aside pattern:
- Read: Check Redis first, fallback to database, then cache result
- Write: Update database first, then invalidate/update Redis cache

Key Schema:
- library:doc:{document_id} -> JSON document metadata (TTL: 10 minutes)

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import json
import logging
from typing import Any, Dict, Optional

from services.redis.redis_async_ops import AsyncRedisOps
from services.redis.redis_client import is_redis_available
from services.utils.error_types import REDIS_ERRORS

logger = logging.getLogger(__name__)

# Redis key prefixes
DOCUMENT_KEY_PREFIX = "library:doc:"
# Cache TTLs (in seconds)
DOCUMENT_CACHE_TTL = 600  # 10 minutes - document metadata changes infrequently


class LibraryRedisCache:
    """Shared image metadata for library documents."""

    def _get_document_key(self, document_id: int) -> str:
        """Get Redis key for document metadata."""
        return f"{DOCUMENT_KEY_PREFIX}{document_id}"

    async def get_document_metadata(self, document_id: int) -> Optional[Dict[str, Any]]:
        """
        Get document metadata from Redis cache.

        Args:
            document_id: Document ID

        Returns:
            Cached metadata dict or None if not cached
        """
        if not is_redis_available():
            return None

        try:
            key = self._get_document_key(document_id)
            cached = await AsyncRedisOps.get(key)

            if cached:
                try:
                    data = json.loads(cached)
                    logger.debug("[LibraryCache] Cache hit for document %s", document_id)
                    return data
                except (json.JSONDecodeError, KeyError, ValueError) as e:
                    logger.warning(
                        "[LibraryCache] Corrupted cache for document %s: %s",
                        document_id,
                        e,
                    )
                    # Preserve any newer concurrent fill.
                    await AsyncRedisOps.compare_and_delete(key, cached)
                    return None
        except REDIS_ERRORS as e:
            logger.warning("[LibraryCache] Redis error getting document %s: %s", document_id, e)
            return None

        return None

    async def cache_document_metadata(self, document_id: int, metadata: Dict[str, Any]) -> bool:
        """
        Cache document metadata in Redis.

        Args:
            document_id: Document ID
            metadata: Metadata dict to cache

        Returns:
            True if cached successfully, False otherwise
        """
        if not is_redis_available():
            return False

        try:
            key = self._get_document_key(document_id)
            data = json.dumps(metadata, default=str)
            success = await AsyncRedisOps.set_with_ttl(key, data, DOCUMENT_CACHE_TTL)

            if success:
                logger.debug("[LibraryCache] Cached document metadata for %s", document_id)
            return success
        except REDIS_ERRORS as e:
            logger.warning("[LibraryCache] Redis error caching document %s: %s", document_id, e)
            return False

    async def invalidate_document(self, document_id: int) -> bool:
        """
        Invalidate document cache and related caches.

        Args:
            document_id: Document ID

        Returns:
            True if invalidated successfully
        """
        if not is_redis_available():
            return False

        try:
            # Delete document metadata
            doc_key = self._get_document_key(document_id)
            await AsyncRedisOps.delete(doc_key)

            logger.debug("[LibraryCache] Invalidated cache for document %s", document_id)
            return True
        except REDIS_ERRORS as e:
            logger.warning(
                "[LibraryCache] Redis error invalidating document %s: %s",
                document_id,
                e,
            )
            return False
