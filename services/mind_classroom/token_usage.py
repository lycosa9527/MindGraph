"""Token usage tracking for Mind Classroom LLM / Wan calls."""

from __future__ import annotations

import logging
from typing import Any, Optional

from services.llm.manual_usage import track_buffer_unless_coin_user
from services.utils.error_types import BACKGROUND_INFRA_ERRORS

logger = logging.getLogger(__name__)


async def track_classroom_usage(
    *,
    model_alias: str,
    usage: Optional[dict[str, Any]],
    request_type: str,
    user_id: Optional[int],
    organization_id: Optional[int],
    job_id: str,
    response_time: float,
    success: bool,
) -> None:
    """Best-effort token tracker write."""
    try:
        await track_buffer_unless_coin_user(
            model_alias=model_alias,
            usage_data=usage,
            request_type=request_type,
            user_id=user_id,
            organization_id=organization_id,
            conversation_id=job_id,
            endpoint_path="/api/mind-classroom/jobs",
            response_time=response_time,
            success=success,
        )
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("[MindClassroom] Token tracking failed: %s", exc)
