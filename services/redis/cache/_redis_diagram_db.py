"""PostgreSQL writes behind the diagram cache (the durable half of write-through).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from sqlalchemy import text
from sqlalchemy import update as sa_update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from models.domain.diagrams import Diagram
from services.redis.cache.diagram_save_errors import STALE_ACCOUNT_SAVE_ERROR, describe_diagram_db_error
from services.utils.error_types import DATABASE_ERRORS
from services.utils.typing_helpers import result_rowcount
from utils.db.session_open import user_rls_session

logger = logging.getLogger(__name__)


async def create_diagram_row(
    user_id: int,
    diagram_id: str,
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
) -> Tuple[bool, Optional[str]]:
    """Create new diagram in database using INSERT ... RETURNING to confirm in one query."""
    try:
        async with user_rls_session(user_id, organization_id) as db:
            try:
                owner = await db.execute(text("SELECT id FROM users WHERE id = :uid"), {"uid": user_id})
                if owner.scalar_one_or_none() is None:
                    return False, STALE_ACCOUNT_SAVE_ERROR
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
                stmt = pg_insert(Diagram).values(**values).returning(Diagram.id)
                result = await db.execute(stmt)
                await db.commit()
                if result.scalar_one_or_none() == diagram_id:
                    return True, None
                return False, "Failed to save diagram to database"
            except DATABASE_ERRORS as exc:
                await db.rollback()
                logger.error("[DiagramCache] Database create failed: %s", exc)
                return False, describe_diagram_db_error(exc)
    except DATABASE_ERRORS as exc:
        logger.error("[DiagramCache] Database connection failed: %s", exc)
        return False, describe_diagram_db_error(exc)


async def update_diagram_meta_row(
    diagram_id: str,
    user_id: int,
    title: str,
    thumbnail: Optional[str],
    updated_at: datetime,
) -> bool:
    """Update title/thumbnail only (spec column untouched)."""
    try:
        async with user_rls_session(user_id) as db:
            try:
                stmt = (
                    sa_update(Diagram)
                    .where(Diagram.id == diagram_id, Diagram.user_id == user_id)
                    .values(
                        title=title,
                        thumbnail=thumbnail,
                        updated_at=updated_at,
                    )
                )
                result = await db.execute(stmt)
                if result_rowcount(result) == 0:
                    return False
                await db.commit()
                return True
            except DATABASE_ERRORS as exc:
                await db.rollback()
                logger.error("[DiagramCache] meta-only DB update failed: %s", exc)
                return False
    except DATABASE_ERRORS as exc:
        logger.error("[DiagramCache] meta-only DB connection failed: %s", exc)
        return False


async def update_diagram_row(
    diagram_id: str,
    user_id: int,
    title: str,
    spec: Dict[str, Any],
    thumbnail: Optional[str],
    updated_at: datetime,
    organization_id: Optional[int] = None,
) -> Tuple[bool, Optional[str]]:
    """Update diagram in database."""
    try:
        async with user_rls_session(user_id, organization_id) as db:
            try:
                stmt = (
                    sa_update(Diagram)
                    .where(Diagram.id == diagram_id, Diagram.user_id == user_id)
                    .values(
                        title=title,
                        spec=spec,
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
                logger.error("[DiagramCache] Database update failed: %s", exc)
                return False, describe_diagram_db_error(exc)
    except DATABASE_ERRORS as exc:
        logger.error("[DiagramCache] Database connection failed: %s", exc)
        return False, describe_diagram_db_error(exc)
