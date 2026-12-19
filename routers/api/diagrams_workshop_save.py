"""Order ordinary spec PUTs against workshop start, final save and retirement."""

import json
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.diagrams import Diagram
from services.diagram.postgres_text import diagram_payload_needs_nul_strip, postgres_diagram_payload
from services.online_collab.core.online_collab_stop import close_workshop
from services.online_collab.lifecycle.online_collab_expiry import is_online_collab_expired
from services.redis.cache._redis_diagram_cache_helpers import diagram_spec_size_error
from services.redis.cache.diagram_save_errors import describe_diagram_db_error
from services.redis.cache.redis_diagram_cache import get_diagram_cache
from services.redis.redis_async_client import get_async_redis
from services.utils.error_types import DATABASE_ERRORS
from utils.db.session_open import user_rls_session

logger = logging.getLogger(__name__)


async def _resolve_conflict(db: AsyncSession, owner_id: int, diagram_id: str) -> str:
    """Finalize an expired room on demand, never replay a PUT over its last edits."""
    row = (
        await db.execute(
            select(Diagram.workshop_code, Diagram.workshop_expires_at).where(
                Diagram.id == diagram_id, Diagram.user_id == owner_id, ~Diagram.is_deleted
            )
        )
    ).one_or_none()
    if row is not None and row.workshop_code:
        if not is_online_collab_expired(row.workshop_expires_at):
            return (
                "Diagram is in a live collaboration session — changes must be made through the collaboration interface."
            )
        if not await close_workshop(db, get_async_redis(), diagram_id, row.workshop_code, owner_id, "expired"):
            return "The previous workshop has not finished saving. Please retry shortly."
    return "Diagram was modified elsewhere; reload and retry."


async def save_spec_outside_workshop(
    owner_id: int,
    diagram_id: str,
    organization_id: int | None,
    existing: dict[str, Any],
    expected_updated_at: datetime,
    title: str,
    spec: dict[str, Any],
    thumbnail: str | None,
) -> dict[str, Any]:
    """Compare and write on the same row that workshop start and stop lock."""
    encoded = json.dumps(spec)
    if diagram_payload_needs_nul_strip(title, encoded, thumbnail):
        title, spec, thumbnail = postgres_diagram_payload(title, spec, thumbnail)
        encoded = json.dumps(spec)
    if error := diagram_spec_size_error(spec, encoded):
        raise HTTPException(status_code=400, detail=error)

    # The code remains set through expiry until the final flush commits. The
    # revision also rejects a PUT that read before a concurrent close or save.
    stmt = (
        update(Diagram)
        .where(
            Diagram.id == diagram_id,
            Diagram.user_id == owner_id,
            ~Diagram.is_deleted,
            Diagram.workshop_code.is_(None),
            Diagram.updated_at == expected_updated_at.astimezone(UTC).replace(tzinfo=None),
        )
        .values(title=title, spec=spec, thumbnail=thumbnail, updated_at=datetime.now(UTC).replace(tzinfo=None))
        .returning(Diagram.updated_at)
    )
    conflict = ""
    try:
        async with user_rls_session(owner_id, organization_id) as db:
            saved_at = await db.scalar(stmt)
            if saved_at is None:
                conflict = await _resolve_conflict(db, owner_id, diagram_id)
            else:
                await db.commit()
    except DATABASE_ERRORS as exc:
        logger.error("[Diagrams] Spec save failed diagram=%s: %s", diagram_id, exc)
        raise HTTPException(status_code=400, detail=describe_diagram_db_error(exc)) from exc

    # Drop stale cached revisions on conflict too, so reload can recover.
    await get_diagram_cache().invalidate_diagram_for_owner_and_grantees(owner_id, diagram_id)
    if saved_at is None:
        raise HTTPException(status_code=409, detail=conflict)
    return {**existing, "title": title, "spec": spec, "thumbnail": thumbnail, "updated_at": saved_at.isoformat()}
