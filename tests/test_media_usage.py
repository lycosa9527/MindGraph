"""Media proxy tokens and MindBot admin-copy exclusion."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services.admin.school_feature_usage_catalog import resolve_token_module
from services.features.media_usage import (
    IMAGE_PROXY_TOKENS,
    audio_proxy_tokens,
    image_batch_usage,
    merge_enhance_and_image_usage,
    proxy_usage,
    settle_media_usage,
    tts_proxy_tokens,
)
from utils.auth.thinking_coin_config import CANVAS_ASSIST_REQUEST_TYPES
from utils.auth.token_stats_queries import (
    MINDBOT_TOKEN_ENDPOINT,
    token_usage_excluding_mindbot_copy,
)


def test_audio_proxy_matches_voice_notes_rate() -> None:
    """One audio second maps to 100 input tokens plus transcript chars."""
    usage = audio_proxy_tokens(2.0, transcript_chars=7)
    assert usage["prompt_tokens"] == 200
    assert usage["completion_tokens"] == 7
    assert usage["total_tokens"] == 207


def test_tts_proxy_has_a_floor() -> None:
    """Short TTS lines still record a minimum proxy."""
    assert tts_proxy_tokens(0)["total_tokens"] == 0
    assert tts_proxy_tokens(3)["total_tokens"] == 50
    assert tts_proxy_tokens(20)["total_tokens"] == 80


def test_proxy_usage_splits_output() -> None:
    """Output tokens are subtracted from the proxy total."""
    usage = proxy_usage(100, output_tokens=15)
    assert usage == {"prompt_tokens": 85, "completion_tokens": 15, "total_tokens": 100}


def test_media_request_types_map_to_school_modules() -> None:
    """School feature cards keep the new media request types."""
    assert resolve_token_module("canvas_asr") == "canvas"
    assert resolve_token_module("canvas_live_translate") == "canvas"
    assert resolve_token_module("kitty_asr") == "kitty"
    assert resolve_token_module("kitty_tts") == "kitty"
    assert resolve_token_module("knowledge_ocr") == "knowledge"
    assert resolve_token_module("knowledge_file_asr") == "knowledge"
    assert resolve_token_module("knowledge_embed") == "knowledge"
    assert resolve_token_module("canvas_vision") == "canvas"
    assert resolve_token_module("clip_lesson_asr") == "knowledge"
    assert resolve_token_module("mindmate", MINDBOT_TOKEN_ENDPOINT) == "dingtalk"


def test_wan_usage_falls_back_to_image_proxy() -> None:
    """Wan batches without token fields still record a per-image proxy."""
    usage = image_batch_usage({"image_count": 3, "size": "1280*720"}, 1)
    assert usage["total_tokens"] == 3 * IMAGE_PROXY_TOKENS


def test_t2i_usage_adds_image_proxy_to_enhance_tokens() -> None:
    """Text-to-image totals include prompt-enhance tokens and the image proxy."""
    usage = merge_enhance_and_image_usage({"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15})
    assert usage["total_tokens"] == 15 + IMAGE_PROXY_TOKENS


@pytest.mark.asyncio
async def test_coin_media_inserts_token_row_without_debit() -> None:
    """Coin-user media still writes token_usage when the call is not billed."""
    snapshot = MagicMock()
    insert = AsyncMock()
    session = MagicMock()
    session.commit = AsyncMock()
    session_cm = MagicMock()
    session_cm.__aenter__ = AsyncMock(return_value=session)
    session_cm.__aexit__ = AsyncMock(return_value=None)
    with (
        patch(
            "services.features.media_usage.record_manual_usage",
            new=AsyncMock(return_value=snapshot),
        ),
        patch(
            "services.features.media_usage.thinking_coins_apply_to_user",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "services.features.media_usage.thinking_coin_post_llm_success",
            new=AsyncMock(),
        ) as debit,
        patch(
            "services.features.media_usage.insert_token_usage_row",
            new=insert,
        ),
        patch(
            "services.features.media_usage.user_rls_session",
            return_value=session_cm,
        ),
        patch(
            "services.features.media_usage._organization_id_for_user",
            new=AsyncMock(return_value=2),
        ),
    ):
        await settle_media_usage(
            user_id=9,
            organization_id=2,
            request_type="knowledge_ocr",
            model_alias="qwen-vl",
            usage_data=proxy_usage(400),
            endpoint_path="/internal/knowledge-ingest",
            response_time=0.0,
        )
    insert.assert_awaited_once()
    debit.assert_not_called()
    session.commit.assert_awaited_once()


def test_canvas_media_uses_assist_coin_price() -> None:
    """Canvas ASR, live translate, and Kitty speech use the canvas-assist price."""
    assert "canvas_asr" in CANVAS_ASSIST_REQUEST_TYPES
    assert "canvas_live_translate" in CANVAS_ASSIST_REQUEST_TYPES
    assert "kitty_asr" in CANVAS_ASSIST_REQUEST_TYPES
    assert "kitty_tts" in CANVAS_ASSIST_REQUEST_TYPES


def test_mindbot_copy_filter_excludes_internal_endpoint() -> None:
    """Admin token sums skip MindBot rows already counted from usage events."""
    clause = token_usage_excluding_mindbot_copy()
    compiled = str(clause.compile(compile_kwargs={"literal_binds": True}))
    assert MINDBOT_TOKEN_ENDPOINT in compiled
