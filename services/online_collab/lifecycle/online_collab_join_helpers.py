"""Helpers for joining a workshop (Redis restore from DB).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import json
import logging
from datetime import UTC, datetime
from typing import Any

from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.diagrams import Diagram
from services.auth.expert_school_binding import bound_org_ids_for_user
from services.online_collab.core.online_collab_manager_access import get_online_collab_manager
from services.online_collab.lifecycle.online_collab_expiry import expires_at_to_unix, persistence_ttl, remaining_seconds
from services.online_collab.redis.online_collab_redis_keys import (
    code_to_diagram_key,
    session_closing_key,
    session_key,
    session_meta_key,
)
from utils.db.rls_context import RlsContext, scoped_rls_context

logger = logging.getLogger(__name__)

_RESTORE_SESSION = """
if redis.call('EXISTS', KEYS[2]) == 1 then return 0 end
local binding = redis.call('GET', KEYS[1])
local meta_id = redis.call('HGET', KEYS[4], 'diagram_id')
if binding and binding ~= ARGV[1] then return 0 end
if meta_id and meta_id ~= ARGV[1] then return 0 end
if tonumber(redis.call('TIME')[1]) >= tonumber(ARGV[4]) then return 0 end
if not binding then
    if not meta_id and redis.call('EXISTS', KEYS[3]) == 1 then return 0 end
    redis.call('SET', KEYS[1], ARGV[1], 'EX', ARGV[2])
end
redis.call('SET', KEYS[3], ARGV[3], 'EXAT', ARGV[4], 'NX')
if meta_id then return 1 end
return 2
"""


async def restore_online_collab_redis_from_db_row(
    db: AsyncSession,
    redis: Any,
    code: str,
    diagram: Diagram,
) -> bool:
    """Repair missing admission keys for an authorized join, never extend the room."""
    expires_at = diagram.workshop_expires_at
    if expires_at is None:
        return False
    diagram_id = diagram.id
    owner_id = diagram.user_id
    deadline = expires_at_to_unix(expires_at)
    session_data = {
        "diagram_id": diagram_id,
        "owner_id": str(diagram.user_id),
        "created_at": (
            diagram.workshop_started_at.isoformat() if diagram.workshop_started_at else datetime.now(tz=UTC).isoformat()
        ),
    }
    async with scoped_rls_context(db, RlsContext.for_celery_user(owner_id)):
        # A viewer may read the room but not lock its row. Revalidate as the
        # owner and pin the code until the restoration is complete.
        current = await db.scalar(
            select(Diagram.id)
            .where(
                Diagram.id == diagram_id,
                Diagram.user_id == owner_id,
                Diagram.workshop_code == code,
                Diagram.workshop_started_at == diagram.workshop_started_at,
                Diagram.workshop_expires_at == expires_at,
                Diagram.workshop_visibility == diagram.workshop_visibility,
                ~Diagram.is_deleted,
            )
            .with_for_update(read=True)
        )
        ttl = remaining_seconds(expires_at)
        if current is None or not ttl:
            return False
        restored = await redis.eval(
            _RESTORE_SESSION,
            4,
            code_to_diagram_key(code),
            session_closing_key(code),
            session_key(code),
            session_meta_key(code),
            diagram_id,
            persistence_ttl(ttl),
            json.dumps(session_data),
            deadline,
        )
        if restored != 2:
            return restored == 1
        owner = await db.scalar(select(User).where(User.id == owner_id))
        bound_org_ids = await bound_org_ids_for_user(db, owner) if owner else []

    try:
        await get_online_collab_manager().create_session(
            code=code,
            diagram_id=diagram_id,
            owner_id=owner_id,
            org_id=owner.organization_id if owner else None,
            visibility=diagram.workshop_visibility or "organization",
            expires_at_unix=deadline,
            ttl_sec=ttl,
            title=diagram.title or "",
            owner_name=(owner.name or "") if owner else "",
            extra_org_ids=bound_org_ids,
        )
    except (RedisError, OSError, RuntimeError, TypeError, ValueError, AttributeError) as exc:
        logger.warning(
            "[JoinHelpers] restore: session manager seed failed code=%s: %s",
            code,
            exc,
        )
    return True
