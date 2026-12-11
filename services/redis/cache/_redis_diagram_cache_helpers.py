"""
Redis Diagram Cache Helpers
============================

Helper functions, constants, and database utilities for RedisDiagramCache.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import json
import logging
import os
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.sql.functions import count as sa_count

from models.domain.diagrams import Diagram
from services.redis import keys as _keys
from services.utils.error_types import DATABASE_ERRORS
from utils.db.session_open import user_rls_session

logger = logging.getLogger(__name__)

CACHE_TTL = _keys.TTL_DIAGRAM
# Legacy env default; per-user save caps are tier-based (see utils.auth.school_tier).
MAX_PER_USER = int(os.getenv("DIAGRAM_MAX_PER_USER", "20"))
MAX_SPEC_SIZE_KB = int(os.getenv("DIAGRAM_MAX_SPEC_SIZE_KB", "500"))
# Canvas body stays at MAX_SPEC_SIZE_KB. Extra model diagrams share this
# ceiling. The slot count follows however many models succeeded. Must match
# the frontend.
MAX_SPEC_WITH_LLM_RESULTS_KB = int(os.getenv("DIAGRAM_MAX_SPEC_WITH_LLM_RESULTS_KB", "4000"))


def diagram_spec_size_error(spec: dict[str, Any], spec_json: str) -> Optional[str]:
    """Reject a canvas over 500KB. Specs that store model diagrams use 4000KB."""
    size_kb = len(spec_json.encode("utf-8")) / 1024
    llm_results = spec.get("llm_results")
    if isinstance(llm_results, dict):
        canvas = {key: value for key, value in spec.items() if key != "llm_results"}
        canvas_kb = len(json.dumps(canvas).encode("utf-8")) / 1024
        if canvas_kb > MAX_SPEC_SIZE_KB:
            return f"Diagram spec too large ({canvas_kb:.1f}KB > {MAX_SPEC_SIZE_KB}KB)"
        if size_kb > MAX_SPEC_WITH_LLM_RESULTS_KB:
            return f"Diagram spec too large ({size_kb:.1f}KB > {MAX_SPEC_WITH_LLM_RESULTS_KB}KB)"
        return None
    if size_kb > MAX_SPEC_SIZE_KB:
        return f"Diagram spec too large ({size_kb:.1f}KB > {MAX_SPEC_SIZE_KB}KB)"
    return None


QUOTA_CHECK_ERROR = "Could not verify diagram quota, please retry"

DIAGRAM_KEY = _keys.DIAGRAM
USER_LIST_KEY = _keys.DIAGRAMS_USER_LIST


async def count_diagrams_from_db(
    user_id: int,
    organization_id: Optional[int] = None,
) -> Optional[int]:
    """Count non-deleted diagrams for a user; None when the count cannot be read."""
    try:
        async with user_rls_session(user_id, organization_id) as db:
            result = await db.execute(
                select(sa_count()).select_from(Diagram).where(Diagram.user_id == user_id, Diagram.is_deleted.is_(False))
            )
            return result.scalar_one()
    except DATABASE_ERRORS as exc:
        logger.error("[DiagramCache] Database count failed: %s", exc)
        return None
