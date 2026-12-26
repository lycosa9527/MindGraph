"""PostgreSQL reads and writes behind the diagram cache.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from sqlalchemy import select
from sqlalchemy import update as sa_update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.functions import count as sa_count

from models.domain.auth import User
from models.domain.diagrams import Diagram
from services.diagram.spec_coerce import coerce_diagram_spec
from services.redis.cache._redis_diagram_cache_helpers import QUOTA_CHECK_ERROR
from services.redis.cache.diagram_new_id import assign_id_for_new_diagram
from services.redis.cache.diagram_save_errors import STALE_ACCOUNT_SAVE_ERROR, describe_diagram_db_error
from services.utils.error_types import DATABASE_ERRORS
from services.utils.typing_helpers import result_rowcount
from utils.auth.school_tier_defs import is_unlimited_diagram_limit
from utils.db.session_open import user_rls_session

logger = logging.getLogger(__name__)

# Fetch only the fields not already supplied by a save. In particular, don't
# round-trip the large JSONB spec or thumbnail through INSERT/UPDATE RETURNING.
_METADATA = (
    Diagram.id,
    Diagram.user_id,
    Diagram.diagram_type,
    Diagram.language,
    Diagram.created_at,
    Diagram.updated_at,
    Diagram.is_deleted,
    Diagram.is_pinned,
    Diagram.folder_id,
    Diagram.library_saved_at,
    Diagram.knowledge_package_id,
)


def _detail(metadata: Any, title: str, spec: Dict[str, Any], thumbnail: Optional[str]) -> Dict[str, Any]:
    data = dict(metadata)
    for field in ("created_at", "updated_at", "library_saved_at"):
        if data[field] is not None:
            data[field] = data[field].isoformat()
    data.update(title=title, spec=spec, thumbnail=thumbnail)
    return data


async def load_diagram_row(user_id: int, diagram_id: str) -> Optional[Dict[str, Any]]:
    """Read one active diagram without loading its owner, folder or snapshots."""
    async with user_rls_session(user_id) as db:
        result = await db.execute(
            select(*_METADATA, Diagram.title, Diagram.spec, Diagram.thumbnail).where(
                Diagram.id == diagram_id,
                Diagram.user_id == user_id,
                Diagram.is_deleted.is_(False),
            )
        )
        row = result.mappings().one_or_none()
    if row is None:
        return None
    return _detail(row, row["title"], coerce_diagram_spec(row["spec"]), row["thumbnail"])


async def _reserve_diagram_id(db: AsyncSession, user_id: int, cap: int) -> tuple[str | None, str | None]:
    """Serialize capped creates through the insert using the owner's row lock."""
    owner = select(User.id).where(User.id == user_id)
    limited = not is_unlimited_diagram_limit(cap)
    if limited:
        # FOR NO KEY UPDATE allows unrelated FK checks. Count in a separate
        # statement so READ COMMITTED sees the preceding creator's commit.
        owner = owner.with_for_update(key_share=True)
    if (await db.execute(owner)).scalar_one_or_none() is None:
        return None, STALE_ACCOUNT_SAVE_ERROR
    count = 0
    if limited:
        try:
            result = await db.execute(
                select(sa_count()).select_from(Diagram).where(Diagram.user_id == user_id, Diagram.is_deleted.is_(False))
            )
            count = result.scalar_one()
        except DATABASE_ERRORS as exc:
            logger.error("[DiagramCache] Database count failed: %s", exc)
            return None, QUOTA_CHECK_ERROR
    return assign_id_for_new_diagram(cap, count)


async def create_diagram_row(
    user_id: int,
    diagram_cap: int,
    title: str,
    diagram_type: str,
    spec: Dict[str, Any],
    language: str,
    thumbnail: Optional[str],
    created_at: datetime,
    organization_id: Optional[int] = None,
    *,
    source_channel: Optional[str] = None,
    conversation_id: Optional[str] = None,
    dify_user_key: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Check quota and insert within one transaction, returning committed metadata."""
    try:
        async with user_rls_session(user_id, organization_id) as db:
            try:
                diagram_id, error = await _reserve_diagram_id(db, user_id, diagram_cap)
                if diagram_id is None:
                    return None, error
                values: Dict[str, Any] = {
                    "id": diagram_id,
                    "user_id": user_id,
                    "title": title,
                    "diagram_type": diagram_type,
                    "spec": spec,
                    "language": language,
                    "thumbnail": thumbnail,
                    "created_at": created_at,
                    "updated_at": created_at,
                    "is_deleted": False,
                }
                if source_channel:
                    values["source_channel"] = source_channel.strip()[:32]
                if conversation_id:
                    values["conversation_id"] = conversation_id.strip()[:128]
                if dify_user_key:
                    values["dify_user_key"] = dify_user_key.strip()[:256]
                stmt = pg_insert(Diagram).values(**values).returning(*_METADATA)
                result = await db.execute(stmt)
                row = result.mappings().one()
                await db.commit()
                return _detail(row, title, spec, thumbnail), None
            except DATABASE_ERRORS as exc:
                await db.rollback()
                logger.error("[DiagramCache] Database create failed: %s", exc)
                return None, describe_diagram_db_error(exc)
    except DATABASE_ERRORS as exc:
        logger.error("[DiagramCache] Database connection failed: %s", exc)
        return None, describe_diagram_db_error(exc)


async def update_diagram_meta_row(
    diagram_id: str,
    user_id: int,
    title: str,
    thumbnail: Optional[str],
    updated_at: datetime,
) -> Tuple[bool, Optional[str]]:
    """Update title/thumbnail only (spec column untouched)."""
    try:
        async with user_rls_session(user_id) as db:
            try:
                stmt = (
                    sa_update(Diagram)
                    .where(Diagram.id == diagram_id, Diagram.user_id == user_id, Diagram.is_deleted.is_(False))
                    .values(
                        title=title,
                        thumbnail=thumbnail,
                        updated_at=updated_at,
                    )
                )
                result = await db.execute(stmt)
                if result_rowcount(result) == 0:
                    return False, "Diagram not found"
                await db.commit()
                return True, None
            except DATABASE_ERRORS as exc:
                await db.rollback()
                logger.error("[DiagramCache] meta-only DB update failed: %s", exc)
                return False, "Failed to update diagram metadata"
    except DATABASE_ERRORS as exc:
        logger.error("[DiagramCache] meta-only DB connection failed: %s", exc)
        return False, "Failed to update diagram metadata"


async def update_diagram_row(
    diagram_id: str,
    user_id: int,
    title: str,
    spec: Dict[str, Any],
    thumbnail: Optional[str],
    updated_at: datetime,
    organization_id: Optional[int] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Update diagram in database."""
    try:
        async with user_rls_session(user_id, organization_id) as db:
            try:
                stmt = (
                    sa_update(Diagram)
                    .where(Diagram.id == diagram_id, Diagram.user_id == user_id, Diagram.is_deleted.is_(False))
                    .values(
                        title=title,
                        spec=spec,
                        thumbnail=thumbnail,
                        updated_at=updated_at,
                    )
                    .returning(*_METADATA)
                )
                result = await db.execute(stmt)
                row = result.mappings().one_or_none()
                if row is None:
                    return None, "Diagram not found"
                await db.commit()
                return _detail(row, title, spec, thumbnail), None
            except DATABASE_ERRORS as exc:
                await db.rollback()
                logger.error("[DiagramCache] Database update failed: %s", exc)
                return None, describe_diagram_db_error(exc)
    except DATABASE_ERRORS as exc:
        logger.error("[DiagramCache] Database connection failed: %s", exc)
        return None, describe_diagram_db_error(exc)
