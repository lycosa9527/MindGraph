"""Manual usage recording skips the Redis buffer for thinking-coin users."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from services.llm.manual_usage import record_manual_usage, track_buffer_unless_coin_user


@pytest.mark.asyncio
async def test_coin_user_gets_snapshot_without_buffer_write() -> None:
    """Trial coin users skip Redis and return a snapshot for the settle insert."""
    tracker = AsyncMock()
    with (
        patch(
            "services.llm.manual_usage.thinking_coins_apply_to_user",
            new=AsyncMock(return_value=True),
        ),
        patch("services.llm.manual_usage.get_token_tracker", return_value=tracker),
        patch(
            "services.llm.manual_usage.build_token_usage_snapshot",
            return_value={"ok": True},
        ) as snapshot,
    ):
        result = await record_manual_usage(
            model_alias="qwen",
            usage_data={"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7},
            request_type="diagram_optimize",
            user_id=9,
            organization_id=2,
        )
    assert result == {"ok": True}
    snapshot.assert_called_once()
    tracker.track_usage.assert_not_called()


@pytest.mark.asyncio
async def test_paid_user_writes_token_buffer() -> None:
    """Paid users write the Redis token buffer."""
    tracker = AsyncMock()
    with (
        patch(
            "services.llm.manual_usage.thinking_coins_apply_to_user",
            new=AsyncMock(return_value=False),
        ),
        patch("services.llm.manual_usage.get_token_tracker", return_value=tracker),
    ):
        result = await record_manual_usage(
            model_alias="qwen",
            usage_data={"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7},
            request_type="diagram_optimize",
            user_id=9,
            organization_id=2,
        )
    assert result is None
    tracker.track_usage.assert_awaited_once()


@pytest.mark.asyncio
async def test_chat_with_usage_caller_skips_coin_buffer() -> None:
    """Callers of chat_with_usage must not buffer a second coin-user row."""
    tracker = AsyncMock()
    with (
        patch(
            "services.llm.manual_usage.thinking_coins_apply_to_user",
            new=AsyncMock(return_value=True),
        ),
        patch("services.llm.manual_usage.get_token_tracker", return_value=tracker),
    ):
        await track_buffer_unless_coin_user(
            model_alias="qwen",
            usage_data={"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            request_type="mind_classroom_lesson_plan",
            user_id=9,
            organization_id=2,
        )
    tracker.track_usage.assert_not_called()
