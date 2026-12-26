"""Budget and token recording for seminar shared MindMate turns."""

from __future__ import annotations

import logging
from typing import Any, Optional

from models.domain.messages import Language
from services.auth.thinking_coin.usage_wire import (
    assert_llm_usage_budget,
    thinking_coin_post_llm_success_mutation,
)
from services.infrastructure.http.error_handler import (
    ThinkingCoinInsufficientError,
    UserDailyTokenCapExceededError,
)
from services.llm.manual_usage import record_manual_usage
from services.utils.error_types import BACKGROUND_INFRA_ERRORS
from utils.auth.user_daily_token_quota import daily_token_limit_message

logger = logging.getLogger(__name__)

SEMINAR_MINDMATE_ENDPOINT = "/api/mindmate/seminar/dify"


async def seminar_mindmate_budget_error(
    user_id: int,
    organization_id: Optional[int],
    lang: Language = "zh",
) -> Optional[str]:
    """Return a user-facing budget error, or None when the turn may proceed."""
    try:
        await assert_llm_usage_budget(
            user_id,
            organization_id,
            "mindmate",
            estimated_tokens=1,
            lang=lang,
        )
    except UserDailyTokenCapExceededError as exc:
        return daily_token_limit_message(lang, exc.cap)
    except ThinkingCoinInsufficientError as exc:
        return str(exc.user_message or exc)
    return None


async def record_seminar_mindmate_usage(
    *,
    user_id: int,
    organization_id: Optional[int],
    usage: Optional[dict[str, Any]],
    conversation_id: Optional[str],
    response_time: float,
) -> None:
    """Record one seminar Dify turn against the sender."""
    if not usage:
        return
    try:
        snapshot = await record_manual_usage(
            model_alias="dify",
            usage_data=usage,
            request_type="mindmate",
            user_id=user_id,
            organization_id=organization_id,
            conversation_id=conversation_id,
            endpoint_path=SEMINAR_MINDMATE_ENDPOINT,
            response_time=response_time,
            success=True,
        )
        await thinking_coin_post_llm_success_mutation(
            user_id,
            organization_id,
            "mindmate",
            snapshot,
        )
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("[MindmateSeminar] token track failed user=%s: %s", user_id, exc)
