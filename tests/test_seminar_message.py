"""REST seminar lines, the 30-day Redis clock, and a socket that does not save rows."""

from __future__ import annotations

from collections.abc import Awaitable, Coroutine, Iterator
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from routers.api.mindmate_seminar_ws import SEMINAR_SOCKET_INGRESS
from services.features.mindmate_seminar.cited_files import DEFAULT_CITED_FILE_QUERY
from services.features.mindmate_seminar.config import MINDMATE_COLLAB_MAX_LIVE_SECONDS
from services.features.mindmate_seminar.manager import MindmateSeminarManager
from services.features.mindmate_seminar.message_history import PersistedCollabMessage
from services.features.mindmate_seminar.seminar_message import (
    clear_pending_mindmate_turns,
    ensure_live_seminar_room,
    send_seminar_message,
)


@pytest.fixture(autouse=True)
def _isolated_pending_mindmate() -> Iterator[None]:
    clear_pending_mindmate_turns()
    yield
    clear_pending_mindmate_turns()


def _session(**overrides: object) -> MagicMock:
    session = MagicMock()
    session.id = "sess-1"
    session.code = "ABC-DEF"
    session.ended_at = None
    session.started_at = datetime(2026, 10, 1, tzinfo=UTC)
    session.expires_at = datetime(2026, 10, 1, 10, tzinfo=UTC)
    session.organization_id = None
    session.owner_user_id = 7
    session.title = "Seminar"
    session.visibility = "organization"
    session.dify_conversation_id = None
    for key, value in overrides.items():
        setattr(session, key, value)
    return session


def _manager(session: MagicMock) -> MagicMock:
    manager = MagicMock()
    manager.load_session_by_id = AsyncMock(return_value=session)
    manager.user_may_connect = AsyncMock(return_value=True)
    manager.session_is_closing = AsyncMock(return_value=False)
    manager.session_accepts_chat = AsyncMock(return_value=True)
    manager.refresh_participant_ttl = AsyncMock()
    manager.touch_activity = AsyncMock()
    manager.persist_message = AsyncMock(return_value=PersistedCollabMessage(8, 7, "2026-10-01T00:00:00+00:00"))
    manager.publish_live_room = AsyncMock(return_value=True)
    return manager


@pytest.mark.asyncio
async def test_send_seminar_message_saves_and_broadcasts_without_a_socket() -> None:
    """A chat line is stored and pushed even when the sender holds no socket."""
    session = _session()
    manager = _manager(session)
    with (
        patch(
            "services.features.mindmate_seminar.seminar_message.get_mindmate_seminar_manager",
            return_value=manager,
        ),
        patch(
            "services.features.mindmate_seminar.seminar_message.user_observes_seminar",
            AsyncMock(return_value=False),
        ),
        patch(
            "services.features.mindmate_seminar.seminar_message.ensure_live_seminar_room",
            AsyncMock(return_value=True),
        ),
        patch(
            "services.features.mindmate_seminar.seminar_message.broadcast_to_all",
            AsyncMock(),
        ) as broadcast,
    ):
        outcome = await send_seminar_message(
            session_id="sess-1",
            user_id=4,
            username="Ada",
            content="hello",
            to_mindmate=False,
            kind="chat",
        )
    assert outcome.error is None
    assert outcome.saved is not None
    assert outcome.saved.id == 8
    manager.persist_message.assert_awaited_once()
    call = broadcast.await_args
    assert call is not None
    frame = call.args[1]
    assert frame["type"] == "user_message"
    assert frame["content"] == "hello"


@pytest.mark.asyncio
async def test_send_seminar_message_starts_mindmate_for_a_member_mention() -> None:
    """A non-host @MindMate line still starts the shared room reply."""
    session = _session()
    manager = _manager(session)
    with (
        patch(
            "services.features.mindmate_seminar.seminar_message.get_mindmate_seminar_manager",
            return_value=manager,
        ),
        patch(
            "services.features.mindmate_seminar.seminar_message.user_observes_seminar",
            AsyncMock(return_value=False),
        ),
        patch(
            "services.features.mindmate_seminar.seminar_message.ensure_live_seminar_room",
            AsyncMock(return_value=True),
        ),
        patch(
            "services.features.mindmate_seminar.seminar_message.broadcast_to_all",
            AsyncMock(),
        ),
        patch(
            "services.features.mindmate_seminar.seminar_message._mention_aliases",
            AsyncMock(return_value=()),
        ),
        patch(
            "services.features.mindmate_seminar.seminar_message._start_mindmate",
            AsyncMock(return_value=None),
        ) as start_mindmate,
    ):
        outcome = await send_seminar_message(
            session_id="sess-1",
            user_id=4,
            username="林芳",
            content="怎样理解隐性知识显性化 @MindMate",
            to_mindmate=True,
            kind="chat",
        )
    assert outcome.error is None
    start_mindmate.assert_awaited_once()
    called = start_mindmate.await_args
    assert called is not None
    assert called.args[2] == 4
    assert called.args[4] == "林芳"


@pytest.mark.asyncio
async def test_send_seminar_message_queues_mindmate_when_the_room_is_answering() -> None:
    """@MindMate while a reply is in flight is kept and started when the lock frees."""
    session = _session()
    manager = _manager(session)
    schedule = MagicMock()
    created = MagicMock()
    with ExitStack() as stack:
        enter_mindmate_send(stack, manager, schedule)
        stack.enter_context(
            patch(
                "services.features.mindmate_seminar.seminar_message.acquire_dify_stream_lock",
                AsyncMock(return_value=False),
            )
        )
        stack.enter_context(
            patch(
                "services.features.mindmate_seminar.seminar_message.asyncio.create_task",
                created,
            )
        )
        outcome = await send_seminar_message(
            session_id="sess-1",
            user_id=4,
            username="林芳",
            content="@MindMate 帮我写教案",
            to_mindmate=True,
            kind="chat",
        )
    assert outcome.error is None
    assert outcome.warning is None
    schedule.assert_not_called()
    created.assert_called_once()
    queued = created.call_args
    assert queued is not None
    waiter = queued.args[0]
    assert isinstance(waiter, Coroutine)
    waiter.close()


@pytest.mark.asyncio
async def test_two_queued_mindmate_lines_both_start() -> None:
    """A second @MindMate while the room is busy does not erase the first waiting line."""
    session = _session()
    manager = _manager(session)
    manager.resolve_dify_conversation_id = AsyncMock(return_value=None)
    manager.resolve_dify_conversation_server = AsyncMock(return_value=None)
    schedule = MagicMock()
    calls = {"n": 0}
    coros: list[Awaitable[None]] = []

    async def acquire(_code: str) -> bool:
        calls["n"] += 1
        return calls["n"] > 2

    def capture_task(coro: Awaitable[None], *, name: str | None = None) -> MagicMock:
        del name
        coros.append(coro)
        task = MagicMock()
        task.done.return_value = False
        return task

    with ExitStack() as stack:
        enter_mindmate_send(stack, manager, schedule)
        stack.enter_context(
            patch(
                "services.features.mindmate_seminar.seminar_message.acquire_dify_stream_lock",
                acquire,
            )
        )
        stack.enter_context(
            patch(
                "services.features.mindmate_seminar.seminar_message.asyncio.sleep",
                AsyncMock(),
            )
        )
        stack.enter_context(
            patch(
                "services.features.mindmate_seminar.seminar_message.asyncio.create_task",
                capture_task,
            )
        )
        first = await send_seminar_message(
            session_id="sess-1",
            user_id=4,
            username="刘",
            content="什么是三角函数 @MindMate",
            to_mindmate=True,
            kind="chat",
        )
        second = await send_seminar_message(
            session_id="sess-1",
            user_id=4,
            username="刘",
            content="帮我出几道关于三角函数的题目 @MindMate",
            to_mindmate=True,
            kind="chat",
        )
        assert len(coros) == 1
        await coros[0]
    assert first.error is None
    assert second.error is None
    started = [call.kwargs["user_message"] for call in schedule.call_args_list]
    assert any("什么是三角函数" in text for text in started)
    assert any("帮我出几道关于三角函数的题目" in text for text in started)


@pytest.mark.asyncio
async def test_send_seminar_message_rejects_observer() -> None:
    """Observers do not insert a line. Room age does not close the seminar."""
    session = _session()
    manager = _manager(session)
    with (
        patch(
            "services.features.mindmate_seminar.seminar_message.get_mindmate_seminar_manager",
            return_value=manager,
        ),
        patch(
            "services.features.mindmate_seminar.seminar_message.user_observes_seminar",
            AsyncMock(return_value=True),
        ),
    ):
        observed = await send_seminar_message(
            session_id="sess-1",
            user_id=4,
            username="Ada",
            content="hello",
            to_mindmate=False,
            kind="chat",
        )
    assert observed.error == "observer_readonly"
    manager.persist_message.assert_not_awaited()

    aged = _session(started_at=datetime.now(tz=UTC) - timedelta(seconds=MINDMATE_COLLAB_MAX_LIVE_SECONDS))
    aged_manager = _manager(aged)
    with (
        patch(
            "services.features.mindmate_seminar.seminar_message.get_mindmate_seminar_manager",
            return_value=aged_manager,
        ),
        patch(
            "services.features.mindmate_seminar.seminar_message.user_observes_seminar",
            AsyncMock(return_value=False),
        ),
        patch(
            "services.features.mindmate_seminar.seminar_message.ensure_live_seminar_room",
            AsyncMock(return_value=True),
        ),
        patch(
            "services.features.mindmate_seminar.seminar_message.broadcast_to_all",
            AsyncMock(),
        ),
    ):
        kept = await send_seminar_message(
            session_id="sess-1",
            user_id=4,
            username="Ada",
            content="still open",
            to_mindmate=False,
            kind="chat",
        )
    assert kept.error is None
    aged_manager.persist_message.assert_awaited_once()


def test_socket_ingress_does_not_save_chat_or_minutes() -> None:
    """chat and seminar_minutes frames are not a second writer."""
    assert "chat" not in SEMINAR_SOCKET_INGRESS
    assert "seminar_minutes" not in SEMINAR_SOCKET_INGRESS
    assert SEMINAR_SOCKET_INGRESS == frozenset({"ping", "socket_ping", "read"})


@pytest.mark.asyncio
async def test_ensure_live_seminar_room_republishes_when_redis_hash_is_missing() -> None:
    """A live Postgres row rebuilds Redis after the room hash has expired."""
    session = _session(dify_conversation_id="conv-9")
    redis = AsyncMock()
    redis.hexists = AsyncMock(return_value=False)
    owner = MagicMock()
    owner.name = "Ada"
    owner.phone = None
    owner.email = None
    fake_db = AsyncMock()
    fake_result = MagicMock()
    fake_result.scalar_one_or_none.return_value = owner
    fake_db.execute = AsyncMock(return_value=fake_result)
    ctx = AsyncMock()
    ctx.__aenter__.return_value = fake_db
    ctx.__aexit__.return_value = None
    manager = _manager(session)
    with (
        patch(
            "services.features.mindmate_seminar.seminar_message.get_async_redis",
            return_value=redis,
        ),
        patch(
            "services.features.mindmate_seminar.seminar_message.system_rls_session",
            return_value=ctx,
        ),
        patch(
            "services.features.mindmate_seminar.seminar_message.bound_org_ids_for_user",
            AsyncMock(return_value=[3]),
        ),
        patch(
            "services.features.mindmate_seminar.seminar_message.get_mindmate_seminar_manager",
            return_value=manager,
        ),
        patch(
            "services.features.mindmate_seminar.seminar_message.schedule_seminar_cos_sync",
        ) as schedule,
    ):
        ok = await ensure_live_seminar_room(session)
    assert ok is True
    manager.publish_live_room.assert_awaited_once()
    schedule.assert_called_once_with("sess-1")
    kwargs = manager.publish_live_room.await_args.kwargs
    assert kwargs["session_id"] == "sess-1"
    assert kwargs["expires_at"] == session.expires_at
    assert kwargs["dify_conversation_id"] == "conv-9"
    assert kwargs["started_at"] == session.started_at


@pytest.mark.asyncio
async def test_redis_room_ttl_ignores_the_duration_preset() -> None:
    """A 10-hour preset does not shorten the Redis room keys below 30 days."""
    manager = MindmateSeminarManager()
    pipe = MagicMock()
    pipe.execute = AsyncMock(return_value=[])
    redis = MagicMock()
    redis.delete = AsyncMock()
    redis.pipeline.return_value = pipe
    started = datetime(2026, 10, 1, tzinfo=UTC)
    expires_at = started + timedelta(hours=10)
    with patch(
        "services.features.mindmate_seminar.manager.get_async_redis",
        return_value=redis,
    ):
        ok = await manager.publish_live_room(
            code="ABC-DEF",
            session_id="sess-1",
            owner_id=7,
            owner_name="Ada",
            org_id=3,
            title="Seminar",
            visibility="organization",
            expires_at=expires_at,
            dify_conversation_id="conv-9",
            started_at=started,
        )
    assert ok is True
    mapping = pipe.hset.call_args.kwargs["mapping"]
    assert mapping["dify_conversation_id"] == "conv-9"
    assert mapping["started_at"] == str(int(started.timestamp()))
    ttl_values = [call.args[1] for call in pipe.expire.call_args_list]
    assert ttl_values
    assert set(ttl_values) == {MINDMATE_COLLAB_MAX_LIVE_SECONDS}


def enter_mindmate_send(stack: ExitStack, manager: MagicMock, schedule: MagicMock) -> None:
    """Patch a member chat line that starts MindMate."""
    stack.enter_context(
        patch(
            "services.features.mindmate_seminar.seminar_message.get_mindmate_seminar_manager",
            return_value=manager,
        )
    )
    stack.enter_context(
        patch(
            "services.features.mindmate_seminar.seminar_message.user_observes_seminar",
            AsyncMock(return_value=False),
        )
    )
    stack.enter_context(
        patch(
            "services.features.mindmate_seminar.seminar_message.ensure_live_seminar_room",
            AsyncMock(return_value=True),
        )
    )
    stack.enter_context(
        patch(
            "services.features.mindmate_seminar.seminar_message.broadcast_to_all",
            AsyncMock(),
        )
    )
    stack.enter_context(
        patch(
            "services.features.mindmate_seminar.seminar_message._mention_aliases",
            AsyncMock(return_value=()),
        )
    )
    stack.enter_context(
        patch(
            "services.features.mindmate_seminar.seminar_message.acquire_dify_stream_lock",
            AsyncMock(return_value=True),
        )
    )
    stack.enter_context(
        patch(
            "services.features.mindmate_seminar.seminar_message.schedule_assistant_reply",
            schedule,
        )
    )


@pytest.mark.asyncio
async def test_send_seminar_message_passes_cited_file_ids_to_mindmate() -> None:
    """Cited [[sf:]] tokens are loaded for Dify instead of sending only the filename."""
    session = _session()
    manager = _manager(session)
    manager.resolve_dify_conversation_id = AsyncMock(return_value="conv-9")
    manager.resolve_dify_conversation_server = AsyncMock(return_value=1)
    schedule = MagicMock()
    token = "[[sf:11111111-1111-1111-1111-111111111111|notes.docx]]"
    with ExitStack() as stack:
        enter_mindmate_send(stack, manager, schedule)
        outcome = await send_seminar_message(
            session_id="sess-1",
            user_id=4,
            username="陈晓",
            content=f"这份报告对我们的教学有什么启示 @MindMate\n\n{token}",
            to_mindmate=True,
            kind="chat",
        )
    assert outcome.error is None
    kwargs = schedule.call_args.kwargs
    assert kwargs["file_ids"] == ["11111111-1111-1111-1111-111111111111"]
    assert kwargs["user_message"] == "陈晓：这份报告对我们的教学有什么启示"
    assert "notes.docx" not in kwargs["user_message"]


@pytest.mark.asyncio
async def test_send_seminar_message_asks_to_read_files_when_the_line_is_only_a_mention() -> None:
    """A cite plus @MindMate with no extra question still asks Dify to read the files."""
    session = _session()
    manager = _manager(session)
    manager.resolve_dify_conversation_id = AsyncMock(return_value=None)
    manager.resolve_dify_conversation_server = AsyncMock(return_value=None)
    schedule = MagicMock()
    token = "[[sf:aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa|策略.docx]]"
    with ExitStack() as stack:
        enter_mindmate_send(stack, manager, schedule)
        outcome = await send_seminar_message(
            session_id="sess-1",
            user_id=4,
            username="林芳",
            content=f"@MindMate\n\n{token}",
            to_mindmate=True,
            kind="chat",
        )
    assert outcome.error is None
    kwargs = schedule.call_args.kwargs
    assert kwargs["file_ids"] == ["aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"]
    assert kwargs["user_message"] == f"林芳：{DEFAULT_CITED_FILE_QUERY}"
