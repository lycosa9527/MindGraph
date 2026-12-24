"""
Canvas node image generation API (DashScope ``qwen-image-3.0``).
"""

from __future__ import annotations

import logging
import time
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.auth import User
from models.requests.requests_canvas_node_image import (
    CANVAS_NODE_IMAGE_MODEL,
    GenerateCanvasNodeImageRequest,
)
from services.auth.thinking_coin.event_hub import mutation_to_footer
from services.auth.thinking_coin.usage_wire import (
    assert_llm_usage_budget,
    thinking_coin_post_llm_success_mutation,
)
from services.features.media_usage import IMAGE_PROXY_TOKENS, proxy_usage
from services.infrastructure.http.error_handler import LLMServiceError
from services.infrastructure.http.llm_http_errors import (
    is_passthrough_llm_error,
    raise_http_for_llm_error,
)
from services.learning_space.ai_gate import assert_student_ai_capability
from services.llm.manual_usage import record_manual_usage
from services.monitoring.module_activity import schedule_module_activity
from services.t2i.canvas_node_image import (
    CANVAS_NODE_IMAGE_REQUEST_TYPE,
    generate_canvas_node_image_data_url,
)
from utils.auth import get_current_user_or_api_key
from utils.chinese_language_policy import (
    coerce_generation_language,
    simplified_chinese_forbidden,
    to_traditional_chinese,
)

from .diagram_generation import assert_collab_blocks_canvas_ai
from .helpers import check_endpoint_rate_limit, get_rate_limit_identifier

logger = logging.getLogger(__name__)

router = APIRouter(tags=["api"])


@router.post("/canvas/generate_node_image")
async def generate_canvas_node_image(
    req: GenerateCanvasNodeImageRequest,
    request: Request,
    current_user: Optional[User] = Depends(get_current_user_or_api_key),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> dict[str, Any]:
    """Generate a node illustration and return a compressed data URL."""
    if current_user is not None:
        await assert_student_ai_capability(db, current_user, request, "ai_assist")
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "canvas_generate_node_image",
        identifier,
        max_requests=6,
        window_seconds=60,
    )
    await assert_collab_blocks_canvas_ai(req.diagram_id, current_user)

    user_id = current_user.id if current_user and hasattr(current_user, "id") else None
    organization_id = (
        getattr(current_user, "organization_id", None) if current_user and hasattr(current_user, "id") else None
    )
    language = coerce_generation_language((req.language or "zh").strip(), req.prompt)
    prompt = req.prompt
    if simplified_chinese_forbidden():
        prompt = to_traditional_chinese(prompt)

    if current_user and hasattr(current_user, "id"):
        node_label = (req.node_label or "").strip()
        schedule_module_activity(
            user=current_user,
            module="canvas",
            redis_activity_type=CANVAS_NODE_IMAGE_REQUEST_TYPE,
            request=request,
            details={
                "endpoint": "generate_node_image",
                "diagram_type": req.diagram_type,
                "node_id": req.node_id,
            },
            detail=f"node image node={node_label[:24]}",
            usage_source="mindgraph",
            usage_action=CANVAS_NODE_IMAGE_REQUEST_TYPE,
            title=node_label[:50] or "Node image",
            prompt_preview=prompt,
            diagram_id=req.diagram_id,
        )

    started = time.monotonic()
    try:
        if user_id is not None:
            await assert_llm_usage_budget(user_id, organization_id, CANVAS_NODE_IMAGE_REQUEST_TYPE)
        image_data_url = await generate_canvas_node_image_data_url(prompt)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LLMServiceError as exc:
        if is_passthrough_llm_error(exc):
            raise_http_for_llm_error(exc)
        logger.warning("generate_node_image LLM error: %s", exc)
        raise_http_for_llm_error(exc)
    except RuntimeError as exc:
        logger.error("generate_node_image failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=502, detail="Failed to generate image") from exc

    payload: dict[str, Any] = {
        "image_data_url": image_data_url,
        "model": CANVAS_NODE_IMAGE_MODEL,
        "language": language,
    }
    snapshot = await record_manual_usage(
        model_alias=CANVAS_NODE_IMAGE_MODEL,
        usage_data=proxy_usage(IMAGE_PROXY_TOKENS),
        request_type=CANVAS_NODE_IMAGE_REQUEST_TYPE,
        user_id=user_id,
        organization_id=organization_id,
        diagram_type=req.diagram_type,
        endpoint_path="/api/canvas/generate_node_image",
        response_time=time.monotonic() - started,
        success=True,
    )
    if user_id is not None:
        mutation = await thinking_coin_post_llm_success_mutation(
            user_id,
            organization_id,
            CANVAS_NODE_IMAGE_REQUEST_TYPE,
            snapshot,
        )
        footer = mutation_to_footer(mutation)
        if footer:
            payload["thinking_coins"] = footer
    return payload
