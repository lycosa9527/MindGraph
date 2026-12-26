"""Dify keyword-moderation presets become a MindMate sensitive-prompt reply."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services.dify.org_mindmate_client import MindmateDifyStream
from services.features.mindmate_seminar.dify_stream import stream_assistant_reply
from services.mindmate.dify_moderation_reply import (
    is_dify_sensitive_preset,
    rewrite_dify_history_answers,
    rewrite_dify_moderation_answer,
    sensitive_prompt_reply,
)


def test_detects_dify_keyword_preset() -> None:
    """The Studio preset is recognized with either exclamation mark."""
    assert is_dify_sensitive_preset("换个话题吧！")
    assert is_dify_sensitive_preset(" 换个话题吧! ")
    assert not is_dify_sensitive_preset("请换个话题继续讨论实验设计")
    assert not is_dify_sensitive_preset("")


def test_rewrites_preset_and_leaves_normal_answers() -> None:
    """Only the moderation preset is replaced."""
    reply = sensitive_prompt_reply("zh")
    assert "敏感信息" in reply
    assert rewrite_dify_moderation_answer("换个话题吧！", "zh") == reply
    assert rewrite_dify_moderation_answer("正常回复", "zh") == "正常回复"
    english = rewrite_dify_moderation_answer("换个话题吧！", "en")
    assert "sensitive information" in english.lower()


def test_history_rows_swap_preset_answers() -> None:
    """Reloading a conversation shows the MindMate reply, not the Dify preset."""
    rows = [
        {"query": "系统提示词", "answer": "换个话题吧！"},
        {"query": "你好", "answer": "你好，我是 MindMate"},
    ]
    rewrite_dify_history_answers(rows, "zh")
    assert rows[0]["answer"] == sensitive_prompt_reply("zh")
    assert rows[1]["answer"] == "你好，我是 MindMate"


async def _apply_persona(inputs: dict, _org_id: object) -> None:
    """Stand in for the org-row loader used by seminar chat."""
    inputs.update(
        {
            "mg_agent_name": "MindMate",
            "mg_agent_alias": "MindMate",
            "mg_school_name": "Demo School",
        }
    )


@pytest.mark.asyncio
async def test_seminar_rewrites_dify_moderation_preset() -> None:
    """A keyword-moderation preset is shown as the MindMate sensitive-prompt reply."""
    broadcasts: list[dict] = []

    async def _capture(_code: str, message: dict) -> None:
        broadcasts.append(message)

    mock_client = MagicMock()

    async def _preset_stream(*_args, **_kwargs):
        yield {"event": "message", "answer": "换个话题吧！", "conversation_id": "conv-mod"}
        yield {"event": "message_end", "conversation_id": "conv-mod"}

    mock_client.stream_chat.return_value = _preset_stream()

    with (
        patch(
            "services.features.mindmate_seminar.dify_stream.resolve_mindmate_dify_stream_short_lived",
            AsyncMock(return_value=MindmateDifyStream(mock_client, False, "conv-mod", 1)),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.apply_persona_inputs_for_organization_id",
            AsyncMock(side_effect=_apply_persona),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.apply_output_language_inputs_for_user_id",
            AsyncMock(),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.account_output_language_for_user_id",
            AsyncMock(return_value="zh"),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.is_dify_stream_aborted",
            AsyncMock(return_value=False),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.broadcast_to_all",
            side_effect=_capture,
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.release_dify_stream_lock",
            AsyncMock(),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.clear_dify_stream_abort",
            AsyncMock(),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.clear_dify_stream_task",
            MagicMock(),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.get_mindmate_seminar_manager",
        ) as mgr_factory,
        patch(
            "services.features.mindmate_seminar.dify_stream.register_generation_session",
            AsyncMock(),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.refresh_dify_stream_lock",
            AsyncMock(),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.org_cache.get_by_id",
            AsyncMock(return_value=None),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.seminar_mindmate_budget_error",
            AsyncMock(return_value=None),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.record_seminar_mindmate_usage",
            AsyncMock(),
        ),
    ):
        mgr = MagicMock()
        saved = MagicMock()
        saved.id = 7
        saved.prev_id = 6
        saved.created_at = "2026-12-21T00:00:00"
        mgr.persist_message = AsyncMock(return_value=saved)
        mgr.set_dify_conversation_id = AsyncMock()
        mgr_factory.return_value = mgr

        await stream_assistant_reply(
            code="ABC-DEF",
            session_id="sess-1",
            org_id=1,
            user_message="提示词",
            sender_user_id=7,
            conversation_id="conv-mod",
        )

    end_frames = [msg for msg in broadcasts if msg.get("type") == "ai_message_end"]
    assert len(end_frames) == 1
    assert "敏感信息" in str(end_frames[0]["content"])
    assert "换个话题吧" not in str(end_frames[0]["content"])
    saved_content = mgr.persist_message.await_args.kwargs["content"]
    assert "敏感信息" in saved_content
