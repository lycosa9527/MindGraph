"""
Canvas one-click diagram optimize API (DashScope ``qwen3.8-flash``).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
import time
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.auth import User
from models.requests.requests_diagram_optimize import DIAGRAM_OPTIMIZE_MODEL, OptimizeDiagramRequest
from services.auth.thinking_coin.event_hub import mutation_to_footer
from services.auth.thinking_coin.usage_wire import (
    assert_llm_usage_budget,
    thinking_coin_post_llm_success_mutation,
)
from services.diagram.optimize import DIAGRAM_OPTIMIZE_REQUEST_TYPE, optimize_diagram_spec
from services.llm.manual_usage import record_manual_usage
from services.infrastructure.http.error_handler import LLMServiceError
from services.infrastructure.http.llm_http_errors import (
    is_passthrough_llm_error,
    raise_http_for_llm_error,
)
from services.learning_space.ai_gate import assert_student_ai_capability
from services.monitoring.module_activity import schedule_module_activity
from utils.auth import get_current_user_or_api_key

from .diagram_generation import assert_collab_blocks_canvas_ai
from .helpers import check_endpoint_rate_limit, get_rate_limit_identifier

logger = logging.getLogger(__name__)

router = APIRouter(tags=["api"])


@router.post("/canvas/optimize_diagram")
async def optimize_diagram(
    req: OptimizeDiagramRequest,
    request: Request,
    current_user: Optional[User] = Depends(get_current_user_or_api_key),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Optimize the current canvas diagram with qwen3.8-flash."""
    if current_user is not None:
        await assert_student_ai_capability(db, current_user, request, "conversational_edit")
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "canvas_optimize_diagram",
        identifier,
        max_requests=12,
        window_seconds=60,
    )
    await assert_collab_blocks_canvas_ai(req.diagram_id, current_user)

    user_id = current_user.id if current_user and hasattr(current_user, "id") else None
    organization_id = (
        getattr(current_user, "organization_id", None) if current_user and hasattr(current_user, "id") else None
    )
    if user_id is not None:
        await assert_llm_usage_budget(user_id, organization_id, DIAGRAM_OPTIMIZE_REQUEST_TYPE)

    if current_user and hasattr(current_user, "id"):
        schedule_module_activity(
            user=current_user,
            module="canvas",
            redis_activity_type="diagram_generation",
            request=request,
            details={"endpoint": "optimize_diagram", "policy": req.policy},
            detail=f"optimize policy={req.policy}",
            usage_source="mindgraph",
            usage_action="diagram_optimize",
            title=f"optimize:{req.policy}",
            prompt_preview=req.diagram_type,
            diagram_id=req.diagram_id,
        )

    started = time.monotonic()
    try:
        spec, usage_data = await optimize_diagram_spec(
            spec=req.spec,
            diagram_type=req.diagram_type,
            policy=req.policy,
            constraints=req.constraints,
            language=req.language,
            user_id=user_id,
            organization_id=organization_id,
            endpoint_path="/api/canvas/optimize_diagram",
        )
    except ValueError as exc:
        detail = str(exc)
        if detail == "diagram_spec_too_large":
            raise HTTPException(status_code=400, detail="Diagram is too large to optimize") from exc
        logger.warning("optimize_diagram parse error: %s", exc)
        raise HTTPException(status_code=502, detail="Optimize produced an invalid result") from exc
    except LLMServiceError as exc:
        if is_passthrough_llm_error(exc):
            raise_http_for_llm_error(exc)
        logger.warning("optimize_diagram LLM error: %s", exc)
        raise_http_for_llm_error(exc)

    payload: dict[str, Any] = {
        "spec": spec,
        "diagram_type": spec.get("type") or req.diagram_type,
        "model": DIAGRAM_OPTIMIZE_MODEL,
    }
    snapshot = await record_manual_usage(
        model_alias=DIAGRAM_OPTIMIZE_MODEL,
        usage_data=usage_data,
        request_type=DIAGRAM_OPTIMIZE_REQUEST_TYPE,
        user_id=user_id,
        organization_id=organization_id,
        diagram_type=req.diagram_type,
        endpoint_path="/api/canvas/optimize_diagram",
        response_time=time.monotonic() - started,
        success=True,
    )
    if user_id is not None:
        mutation = await thinking_coin_post_llm_success_mutation(
            user_id,
            organization_id,
            DIAGRAM_OPTIMIZE_REQUEST_TYPE,
            snapshot,
        )
        footer = mutation_to_footer(mutation)
        if footer:
            payload["thinking_coins"] = footer
    return payload
