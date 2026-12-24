"""Record LLM usage for callers that do not go through LLMService.chat.

Paid users write the Redis token buffer. Trial coin users skip the buffer and
return a snapshot so the coin settle path can insert ``token_usage`` once.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from services.auth.thinking_coin.token_usage_link import (
    TokenUsageSnapshot,
    build_token_usage_snapshot,
)
from services.auth.thinking_coin.usage_wire import thinking_coins_apply_to_user
from services.redis.redis_token_buffer import get_token_tracker
from services.utils.error_types import BACKGROUND_INFRA_ERRORS

logger = logging.getLogger(__name__)


def usage_token_fields(usage_data: Optional[dict[str, Any]]) -> tuple[int, int, int]:
    """Return ``(input_tokens, output_tokens, total_tokens)`` from a usage dict."""
    data = usage_data or {}
    input_tokens = int(data.get("prompt_tokens") or data.get("input_tokens") or 0)
    output_tokens = int(data.get("completion_tokens") or data.get("output_tokens") or 0)
    total_raw = data.get("total_tokens")
    total_tokens = int(total_raw) if total_raw is not None else input_tokens + output_tokens
    return input_tokens, output_tokens, total_tokens


async def record_manual_usage(
    *,
    model_alias: str,
    usage_data: Optional[dict[str, Any]],
    request_type: str,
    user_id: Optional[int],
    organization_id: Optional[int],
    endpoint_path: Optional[str] = None,
    diagram_type: Optional[str] = None,
    api_key_id: Optional[int] = None,
    session_id: Optional[str] = None,
    conversation_id: Optional[str] = None,
    response_time: Optional[float] = None,
    success: bool = True,
    model_provider: Optional[str] = None,
) -> Optional[TokenUsageSnapshot]:
    """Write one usage record. Coin users get a snapshot; others use the buffer."""
    if not usage_data:
        return None
    input_tokens, output_tokens, total_tokens = usage_token_fields(usage_data)
    if total_tokens <= 0 and input_tokens <= 0 and output_tokens <= 0:
        return None
    metadata = {
        "user_id": user_id,
        "organization_id": organization_id,
        "api_key_id": api_key_id,
        "session_id": session_id,
        "conversation_id": conversation_id,
        "request_type": request_type,
        "diagram_type": diagram_type,
        "endpoint_path": endpoint_path,
    }
    duration = float(response_time or 0.0)
    try:
        coins_user = await thinking_coins_apply_to_user(user_id, organization_id)
        if coins_user:
            return build_token_usage_snapshot(
                usage_data,
                metadata,
                model_alias,
                duration,
                success=success,
            )
        tracker = get_token_tracker()
        await tracker.track_usage(
            model_alias=model_alias,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            request_type=request_type,
            diagram_type=diagram_type,
            user_id=user_id,
            organization_id=organization_id,
            api_key_id=api_key_id,
            session_id=session_id,
            conversation_id=conversation_id,
            endpoint_path=endpoint_path,
            response_time=response_time,
            success=success,
            model_provider=model_provider,
        )
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("[ManualUsage] record failed request_type=%s: %s", request_type, exc)
    return None


async def track_buffer_unless_coin_user(
    *,
    model_alias: str,
    usage_data: Optional[dict[str, Any]],
    request_type: str,
    user_id: Optional[int],
    organization_id: Optional[int],
    endpoint_path: Optional[str] = None,
    diagram_type: Optional[str] = None,
    api_key_id: Optional[int] = None,
    conversation_id: Optional[str] = None,
    response_time: Optional[float] = None,
    success: bool = True,
) -> None:
    """Buffer usage after ``chat_with_usage``, which already inserts coin rows."""
    if not usage_data:
        return
    try:
        if await thinking_coins_apply_to_user(user_id, organization_id):
            return
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("[ManualUsage] coin check failed request_type=%s: %s", request_type, exc)
        return
    await record_manual_usage(
        model_alias=model_alias,
        usage_data=usage_data,
        request_type=request_type,
        user_id=user_id,
        organization_id=organization_id,
        endpoint_path=endpoint_path,
        diagram_type=diagram_type,
        api_key_id=api_key_id,
        conversation_id=conversation_id,
        response_time=response_time,
        success=success,
    )
