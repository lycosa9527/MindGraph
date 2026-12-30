"""MindMate collab Dify stream broadcast tests."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from clients.dify import DifyFile
from services.dify.org_mindmate_client import MindmateDifyStream
from services.features.mindmate_seminar.cited_files import CitedFilesBind
from services.features.mindmate_seminar.dify_identity import (
    mindmate_seminar_dify_user_id,
    read_seminar_dify_conversation,
    seminar_dify_conversation_ref,
)
from services.features.mindmate_seminar.dify_stream import stream_assistant_reply


@pytest.fixture(autouse=True)
def seminar_generation_session():
    """Keep stream tests off Redis and the organization database."""
    with (
        patch(
            "services.features.mindmate_seminar.dify_stream.register_generation_session",
            new_callable=AsyncMock,
        ) as register,
        patch(
            "services.features.mindmate_seminar.dify_stream.org_cache.get_by_id",
            new_callable=AsyncMock,
            return_value=None,
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.apply_output_language_inputs_for_user_id",
            new_callable=AsyncMock,
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.account_output_language_for_user_id",
            new_callable=AsyncMock,
            return_value="zh",
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.seminar_mindmate_budget_error",
            new_callable=AsyncMock,
            return_value=None,
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.record_seminar_mindmate_usage",
            new_callable=AsyncMock,
        ),
    ):
        yield register


def test_seminar_dify_ids_carry_install_and_server() -> None:
    """The Dify user names this install, and the stored conversation names its server."""
    assert mindmate_seminar_dify_user_id(1, "sess-1") == "ci_mindmate_seminar_1_sess-1"
    assert mindmate_seminar_dify_user_id(None, "sess-1") == "ci_mindmate_seminar_0_sess-1"
    stored = seminar_dify_conversation_ref("secret-conv-id", 2)
    assert stored == "s2:secret-conv-id"
    assert read_seminar_dify_conversation(stored) == ("secret-conv-id", 2)
    assert read_seminar_dify_conversation("legacy-conv") == ("legacy-conv", None)
    assert seminar_dify_conversation_ref(stored, None) == stored


async def _apply_persona(inputs: dict, _org_id: object) -> None:
    """Stand in for the org-row loader used by the three chat paths."""
    inputs.pop("mg_school_blurb", None)
    inputs.update(
        {
            "mg_agent_name": "MindMate",
            "mg_agent_alias": "MindMate",
            "mg_school_name": "Demo School",
        }
    )


@pytest.mark.asyncio
async def test_ai_message_end_omits_conversation_id() -> None:
    """Client-facing end frames do not expose internal Dify conversation ids."""
    broadcasts: list[dict] = []

    async def _capture(_code: str, message: dict) -> None:
        broadcasts.append(message)

    mock_client = MagicMock()

    with (
        patch(
            "services.features.mindmate_seminar.dify_stream.resolve_mindmate_dify_stream_short_lived",
            AsyncMock(return_value=MindmateDifyStream(mock_client, False, "conv-9", 1)),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.apply_persona_inputs_for_organization_id",
            AsyncMock(side_effect=_apply_persona),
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
    ):
        mgr = MagicMock()
        saved = MagicMock()
        saved.id = 99
        saved.prev_id = 4
        mgr.persist_message = AsyncMock(return_value=saved)
        mgr.set_dify_conversation_id = AsyncMock()
        mgr_factory.return_value = mgr

        async def _one_chunk_stream(*_args, **_kwargs):
            yield {"answer": "Hi", "conversation_id": "secret-conv-id"}

        mock_client.stream_chat.return_value = _one_chunk_stream()

        await stream_assistant_reply(
            code="ABC-DEF",
            session_id="sess-1",
            org_id=1,
            user_message="Hello",
            sender_user_id=7,
            conversation_id="conv-9",
        )

    end_frames = [msg for msg in broadcasts if msg.get("type") == "ai_message_end"]
    assert len(end_frames) == 1
    assert "conversation_id" not in end_frames[0]
    assert end_frames[0]["id"] == 99
    assert end_frames[0]["prev_id"] == 4
    assert mock_client.stream_chat.call_args.kwargs["conversation_id"] == "conv-9"
    assert not any(msg.get("type") == "mindmate_failover" for msg in broadcasts)
    sent = mock_client.stream_chat.call_args.kwargs["inputs"]
    assert sent["mg_dify_user"] == "ci_mindmate_seminar_1_sess-1"
    assert sent["mg_conversation_id"] == "conv-9"
    assert sent["mg_agent_name"] == "MindMate"
    assert sent["mg_school_name"] == "Demo School"
    assert "mg_school_blurb" not in sent
    assert "mg_output_language_name" not in sent
    assert mock_client.stream_chat.call_args.kwargs.get("files") is None


@pytest.mark.asyncio
async def test_stream_attaches_cited_seminar_files() -> None:
    """Text is added to the query only for a cited file Dify did not accept."""
    broadcasts: list[dict] = []

    async def _capture(_code: str, message: dict) -> None:
        broadcasts.append(message)

    mock_client = MagicMock()
    bound = CitedFilesBind(
        excerpt="【附件：策略研究.docx】\n家校协同德育要把冲突点做成课堂问题",
        dify_files=[
            DifyFile(type="document", transfer_method="local_file", upload_file_id="up-1"),
        ],
    )

    with (
        patch(
            "services.features.mindmate_seminar.dify_stream.resolve_mindmate_dify_stream_short_lived",
            AsyncMock(return_value=MindmateDifyStream(mock_client, False, "conv-9", 1)),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.apply_persona_inputs_for_organization_id",
            AsyncMock(side_effect=_apply_persona),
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
            "services.features.mindmate_seminar.dify_stream.bind_cited_files_for_dify",
            AsyncMock(return_value=bound),
        ) as bind_files,
        patch(
            "services.features.mindmate_seminar.dify_stream.org_cache.get_by_id",
            AsyncMock(return_value=None),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.get_mindmate_seminar_manager",
        ) as mgr_factory,
    ):
        mgr = MagicMock()
        saved = MagicMock()
        saved.id = 99
        saved.prev_id = 4
        mgr.persist_message = AsyncMock(return_value=saved)
        mgr.set_dify_conversation_id = AsyncMock()
        mgr_factory.return_value = mgr

        async def _one_chunk_stream(*_args, **_kwargs):
            yield {"answer": "Hi", "conversation_id": "secret-conv-id"}

        mock_client.stream_chat.return_value = _one_chunk_stream()

        await stream_assistant_reply(
            code="ABC-DEF",
            session_id="sess-1",
            org_id=1,
            user_message="陈晓：这份报告对我们的教学有什么启示",
            sender_user_id=7,
            conversation_id="conv-9",
            file_ids=["11111111-1111-1111-1111-111111111111"],
        )

    bind_files.assert_awaited_once()
    kwargs = mock_client.stream_chat.call_args.kwargs
    assert "家校协同德育要把冲突点做成课堂问题" in kwargs["message"]
    assert kwargs["message"].startswith("陈晓：这份报告对我们的教学有什么启示")
    assert kwargs["files"] == bound.dify_files


@pytest.mark.asyncio
async def test_backup_failover_omits_main_conversation_and_notifies() -> None:
    """A fail-over turn does not send the 主服务器 conversation id to 备用服务器."""
    broadcasts: list[dict] = []

    async def _capture(_code: str, message: dict) -> None:
        broadcasts.append(message)

    mock_client = MagicMock()

    async def _one_chunk_stream(*_args, **_kwargs):
        yield {"answer": "Hi", "conversation_id": "backup-conv"}

    mock_client.stream_chat.return_value = _one_chunk_stream()

    with (
        patch(
            "services.features.mindmate_seminar.dify_stream.resolve_mindmate_dify_stream_short_lived",
            AsyncMock(return_value=MindmateDifyStream(mock_client, True, None, 2)),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.apply_persona_inputs_for_organization_id",
            AsyncMock(side_effect=_apply_persona),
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
    ):
        mgr = MagicMock()
        saved = MagicMock()
        saved.id = 3
        saved.prev_id = 2
        saved.created_at = None
        mgr.persist_message = AsyncMock(return_value=saved)
        mgr.set_dify_conversation_id = AsyncMock()
        mgr_factory.return_value = mgr
        await stream_assistant_reply(
            code="ABC-DEF",
            session_id="sess-1",
            org_id=1,
            user_message="Hello",
            sender_user_id=7,
            conversation_id="conv-9",
        )

    room_frames = [msg for msg in broadcasts if msg.get("type") != "mindmate_chain_of_thought"]
    assert room_frames[0] == {"type": "mindmate_failover"}
    assert mock_client.stream_chat.call_args.kwargs["conversation_id"] is None
    assert mock_client.stream_chat.call_args.kwargs["inputs"]["mg_conversation_id"] == "conv-9"
    mgr.set_dify_conversation_id.assert_not_called()


@pytest.mark.asyncio
async def test_workflow_flag_stamps_word_template_marker() -> None:
    """Seminar replies flagged only in workflow outputs still show the Word button."""
    broadcasts: list[dict] = []

    async def _capture(_code: str, message: dict) -> None:
        broadcasts.append(message)

    mock_client = MagicMock()

    async def _flagged_stream(*_args, **_kwargs):
        yield {
            "event": "message",
            "answer": (
                "## 基本信息\n课例名称：《呼吸作用》教学设计\n"
                "## 教学内容分析\n本节围绕细胞呼吸展开。\n"
                "## 学习活动设计\n环节一"
            ),
        }
        yield {
            "event": "workflow_finished",
            "data": {"outputs": {"export_word_template": True}},
        }

    mock_client.stream_chat.return_value = _flagged_stream()

    with (
        patch(
            "services.features.mindmate_seminar.dify_stream.resolve_mindmate_dify_stream_short_lived",
            AsyncMock(return_value=MindmateDifyStream(mock_client, False, None, 1)),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.apply_persona_inputs_for_organization_id",
            AsyncMock(side_effect=_apply_persona),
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
            "services.features.mindmate_seminar.dify_stream.schedule_teaching_reply_artifact",
        ) as schedule_artifact,
    ):
        mgr = MagicMock()
        saved = MagicMock()
        saved.id = 12
        saved.prev_id = 3
        saved.created_at = None
        mgr.persist_message = AsyncMock(return_value=saved)
        mgr.set_dify_conversation_id = AsyncMock()
        mgr_factory.return_value = mgr
        await stream_assistant_reply(
            code="ABC-DEF",
            session_id="sess-1",
            org_id=1,
            user_message="写一节课",
            sender_user_id=7,
            conversation_id=None,
        )
        schedule_artifact.assert_called_once_with(
            code="ABC-DEF",
            session_id="sess-1",
            message_id=12,
            uploader_user_id=7,
        )

    end_frames = [msg for msg in broadcasts if msg.get("type") == "ai_message_end"]
    assert len(end_frames) == 1
    assert "<!-- mg-reply-kind:teaching_instruction -->" in end_frames[0]["content"]
    persisted = mgr.persist_message.await_args.kwargs["content"]
    assert persisted == end_frames[0]["content"]
    chunks = [msg for msg in broadcasts if msg.get("type") == "ai_message_chunk"]
    assert "课例名称：《呼吸作用》教学设计" in chunks[0]["content"]


@pytest.mark.asyncio
async def test_tight_answer_burst_paints_once_after_the_first_piece() -> None:
    """Several pieces in one turn still leave as the first slice plus one burst."""
    broadcasts: list[dict] = []

    async def _capture(_code: str, message: dict) -> None:
        broadcasts.append(message)

    mock_client = MagicMock()

    async def _burst(*_args, **_kwargs):
        yield {"event": "message", "answer": "课"}
        yield {"event": "message", "answer": "例"}
        yield {"event": "message", "answer": "正"}
        yield {"event": "message", "answer": "文"}

    mock_client.stream_chat.return_value = _burst()
    refresh_lock = AsyncMock()

    with (
        patch(
            "services.features.mindmate_seminar.dify_stream.MINDMATE_COLLAB_STREAM_FLUSH_MS",
            80,
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.resolve_mindmate_dify_stream_short_lived",
            AsyncMock(return_value=MindmateDifyStream(mock_client, False, None, 1)),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.apply_persona_inputs_for_organization_id",
            AsyncMock(side_effect=_apply_persona),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.is_dify_stream_aborted",
            AsyncMock(return_value=False),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.refresh_dify_stream_lock",
            refresh_lock,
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
    ):
        mgr = MagicMock()
        saved = MagicMock()
        saved.id = 4
        saved.prev_id = 1
        saved.created_at = None
        mgr.persist_message = AsyncMock(return_value=saved)
        mgr.set_dify_conversation_id = AsyncMock()
        mgr_factory.return_value = mgr
        await stream_assistant_reply(
            code="ABC-DEF",
            session_id="sess-1",
            org_id=1,
            user_message="写一节课",
            sender_user_id=7,
            conversation_id=None,
        )

    chunks = [msg for msg in broadcasts if msg.get("type") == "ai_message_chunk"]
    assert [msg["content"] for msg in chunks] == ["课", "例正文"]
    end_frames = [msg for msg in broadcasts if msg.get("type") == "ai_message_end"]
    assert len(end_frames) == 1
    assert end_frames[0]["content"] == "课例正文"
    assert refresh_lock.await_count == 2


@pytest.mark.asyncio
async def test_error_frame_is_preceded_by_the_held_tail() -> None:
    """Text still in the batch is painted before the room hears that the reply failed."""
    broadcasts: list[dict] = []

    async def _capture(_code: str, message: dict) -> None:
        broadcasts.append(message)

    mock_client = MagicMock()

    async def _then_error(*_args, **_kwargs):
        yield {"event": "message", "answer": "课"}
        yield {"event": "message", "answer": "例"}
        yield {"event": "error", "message": "upstream failed"}

    mock_client.stream_chat.return_value = _then_error()

    with (
        patch(
            "services.features.mindmate_seminar.dify_stream.MINDMATE_COLLAB_STREAM_FLUSH_MS",
            80,
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.resolve_mindmate_dify_stream_short_lived",
            AsyncMock(return_value=MindmateDifyStream(mock_client, False, None, 1)),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.apply_persona_inputs_for_organization_id",
            AsyncMock(side_effect=_apply_persona),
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
        ),
    ):
        await stream_assistant_reply(
            code="ABC-DEF",
            session_id="sess-1",
            org_id=1,
            user_message="写一节课",
            sender_user_id=7,
            conversation_id=None,
        )

    room_frames = [msg for msg in broadcasts if msg.get("type") != "mindmate_chain_of_thought"]
    assert [msg["type"] for msg in room_frames] == ["ai_message_chunk", "ai_message_chunk", "error"]
    assert [msg["content"] for msg in room_frames[:2]] == ["课", "例"]
    assert room_frames[2]["code"] == "dify_error"


@pytest.mark.asyncio
async def test_stream_http_error_notifies_and_releases_the_lock() -> None:
    """A Dify HTTP failure tells the room and frees the stream lock."""
    broadcasts: list[dict] = []

    async def _capture(_code: str, message: dict) -> None:
        broadcasts.append(message)

    release_lock = AsyncMock()
    with (
        patch(
            "services.features.mindmate_seminar.dify_stream.resolve_mindmate_dify_stream_short_lived",
            AsyncMock(side_effect=HTTPException(status_code=503, detail="AI service not configured")),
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
            release_lock,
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
        ),
    ):
        await stream_assistant_reply(
            code="ABC-DEF",
            session_id="sess-1",
            org_id=1,
            user_message="Hello",
            sender_user_id=7,
            conversation_id="conv-9",
        )

    errors = [msg for msg in broadcasts if msg.get("type") == "error"]
    assert len(errors) == 1
    assert errors[0]["code"] == "dify_error"
    release_lock.assert_awaited()


@pytest.mark.asyncio
async def test_quiet_upstream_paints_the_held_tail() -> None:
    """A pause in Dify still releases text that was waiting for the next piece."""
    broadcasts: list[dict] = []

    async def _capture(_code: str, message: dict) -> None:
        broadcasts.append(message)

    mock_client = MagicMock()

    async def _paused(*_args, **_kwargs):
        yield {"event": "message", "answer": "课"}
        yield {"event": "message", "answer": "例"}
        await asyncio.sleep(0.12)
        yield {"event": "message", "answer": "文"}

    mock_client.stream_chat.return_value = _paused()

    with (
        patch(
            "services.features.mindmate_seminar.dify_stream.MINDMATE_COLLAB_STREAM_FLUSH_MS",
            40,
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.resolve_mindmate_dify_stream_short_lived",
            AsyncMock(return_value=MindmateDifyStream(mock_client, False, None, 1)),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.apply_persona_inputs_for_organization_id",
            AsyncMock(side_effect=_apply_persona),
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
    ):
        mgr = MagicMock()
        saved = MagicMock()
        saved.id = 5
        saved.prev_id = 2
        saved.created_at = None
        mgr.persist_message = AsyncMock(return_value=saved)
        mgr.set_dify_conversation_id = AsyncMock()
        mgr_factory.return_value = mgr
        await stream_assistant_reply(
            code="ABC-DEF",
            session_id="sess-1",
            org_id=1,
            user_message="写一节课",
            sender_user_id=7,
            conversation_id=None,
        )

    chunks = [msg["content"] for msg in broadcasts if msg.get("type") == "ai_message_chunk"]
    assert chunks == ["课", "例", "文"]
    end_frames = [msg for msg in broadcasts if msg.get("type") == "ai_message_end"]
    assert end_frames[0]["content"] == "课例文"


@pytest.mark.asyncio
async def test_seminar_stream_links_library_save_to_the_asker(request: pytest.FixtureRequest) -> None:
    """generate_dingtalk can resolve the person who asked before the tool runs."""
    register = request.getfixturevalue("seminar_generation_session")
    mock_client = MagicMock()
    registered_before_stream = {"count": 0}

    async def _one_chunk_stream(*_args, **_kwargs):
        registered_before_stream["count"] = register.await_count
        yield {"answer": "map", "conversation_id": "conv-new"}

    mock_client.stream_chat.return_value = _one_chunk_stream()

    with (
        patch(
            "services.features.mindmate_seminar.dify_stream.resolve_mindmate_dify_stream_short_lived",
            AsyncMock(return_value=MindmateDifyStream(mock_client, False, None, 1)),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.apply_persona_inputs_for_organization_id",
            AsyncMock(side_effect=_apply_persona),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.is_dify_stream_aborted",
            AsyncMock(return_value=False),
        ),
        patch(
            "services.features.mindmate_seminar.dify_stream.broadcast_to_all",
            AsyncMock(),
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
    ):
        mgr = MagicMock()
        saved = MagicMock()
        saved.id = 11
        saved.prev_id = 2
        saved.created_at = None
        mgr.persist_message = AsyncMock(return_value=saved)
        mgr.set_dify_conversation_id = AsyncMock()
        mgr_factory.return_value = mgr
        await stream_assistant_reply(
            code="ABC-DEF",
            session_id="sess-1",
            org_id=1,
            user_message="对比观点",
            sender_user_id=42,
            conversation_id=None,
        )

    assert registered_before_stream["count"] == 1
    first = register.await_args_list[0].kwargs
    assert first["channel"] == "seminar"
    assert first["user_id"] == 42
    assert first["organization_id"] == 1
    assert first["conversation_id"] is None
    assert first["dify_user_id"] == "ci_mindmate_seminar_1_sess-1"
    second = register.await_args_list[1].kwargs
    assert second["user_id"] == 42
    assert second["conversation_id"] == "conv-new"
    assert second["dify_user_id"] == first["dify_user_id"]
