"""MindMate collab automated stop_session uses system RLS."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services.features.mindmate_seminar.idle_monitor import (
    drop_orphan_mindmate_seminar_idle_score,
    start_mindmate_seminar_idle_monitor,
    stop_mindmate_seminar_idle_monitor,
)
from services.features.mindmate_seminar.manager import MindmateSeminarManager


@pytest.mark.asyncio
async def test_stop_session_expired_uses_system_rls_not_owner_actor() -> None:
    """The 30-day sweep loads the row with system RLS (owner actor may be 0)."""
    mgr = MindmateSeminarManager()
    session = MagicMock()
    session.id = "sess-idle"
    session.code = "ABC-DEF"
    session.organization_id = 3
    session.visibility = "network"
    session.ended_at = None
    session.owner_user_id = 99

    fake_sess = AsyncMock()
    fake_result = MagicMock()
    fake_result.scalar_one_or_none.return_value = session
    fake_sess.execute = AsyncMock(return_value=fake_result)

    system_ctx = AsyncMock()
    system_ctx.__aenter__.return_value = fake_sess
    system_ctx.__aexit__.return_value = None

    with (
        patch(
            "services.features.mindmate_seminar.manager.system_rls_session",
            return_value=system_ctx,
        ) as system_rls_mock,
        patch(
            "services.features.mindmate_seminar.manager.abort_dify_stream",
            AsyncMock(),
        ),
        patch(
            "services.features.mindmate_seminar.manager.get_async_redis",
            return_value=None,
        ),
        patch(
            "services.features.mindmate_seminar.manager.broadcast_to_all",
            AsyncMock(),
        ),
    ):
        ok = await mgr.stop_session("sess-idle", 0, reason="expired")

    assert ok is True
    assert system_rls_mock.call_count >= 2
    executed = " ".join(str(call.args[0]) for call in fake_sess.execute.await_args_list if call.args)
    assert "library_saved_at" in executed
    assert "ended_at" in executed


@pytest.mark.asyncio
async def test_stop_session_school_admin_ends_room_without_leader_check() -> None:
    """A school-dashboard close ends the room even when the actor is not the host."""
    mgr = MindmateSeminarManager()
    session = MagicMock()
    session.id = "sess-admin"
    session.code = "ABC-DEF"
    session.organization_id = 3
    session.visibility = "organization"
    session.ended_at = None
    session.owner_user_id = 99

    fake_sess = AsyncMock()
    fake_result = MagicMock()
    fake_result.scalar_one_or_none.return_value = session
    fake_sess.execute = AsyncMock(return_value=fake_result)

    system_ctx = AsyncMock()
    system_ctx.__aenter__.return_value = fake_sess
    system_ctx.__aexit__.return_value = None
    broadcast = AsyncMock()
    leader = AsyncMock()

    with (
        patch(
            "services.features.mindmate_seminar.manager.system_rls_session",
            return_value=system_ctx,
        ),
        patch(
            "services.features.mindmate_seminar.manager.abort_dify_stream",
            AsyncMock(),
        ),
        patch(
            "services.features.mindmate_seminar.manager.get_async_redis",
            return_value=None,
        ),
        patch(
            "services.features.mindmate_seminar.manager.broadcast_to_all",
            broadcast,
        ),
        patch(
            "services.features.mindmate_seminar.manager.actor_is_seminar_leader",
            leader,
        ),
    ):
        ok = await mgr.stop_session("sess-admin", 7, reason="school_admin")

    assert ok is True
    leader.assert_not_awaited()
    kinds = [call.args[1]["type"] for call in broadcast.await_args_list]
    assert "session_ended_shutdown" in kinds
    assert "room_idle_shutdown" not in kinds


@pytest.mark.asyncio
async def test_touch_activity_does_not_recreate_a_purged_room() -> None:
    """A disconnect after teardown must not write a new session hash or idle score."""
    mgr = MindmateSeminarManager()
    redis = AsyncMock()
    redis.hexists = AsyncMock(return_value=False)
    redis.zrem = AsyncMock()
    redis.pipeline = MagicMock()

    with patch(
        "services.features.mindmate_seminar.manager.get_async_redis",
        return_value=redis,
    ):
        await mgr.touch_activity("abc-def")

    redis.pipeline.assert_not_called()
    redis.zrem.assert_awaited()


@pytest.mark.asyncio
async def test_drop_orphan_idle_score_removes_a_missing_room() -> None:
    """Idle scan forgets codes whose live session hash is already gone."""
    redis = AsyncMock()
    redis.exists = AsyncMock(return_value=0)
    redis.zrem = AsyncMock()

    with patch(
        "services.features.mindmate_seminar.idle_monitor.get_async_redis",
        return_value=redis,
    ):
        await drop_orphan_mindmate_seminar_idle_score("ABC-DEF")

    redis.zrem.assert_awaited()
    redis.delete.assert_not_called()


@pytest.mark.asyncio
async def test_idle_monitor_stops_cleanly() -> None:
    """Shutdown can stop the orphan-score loop without cancelling it mid-wait."""
    with patch(
        "services.features.mindmate_seminar.idle_monitor.get_async_redis",
        return_value=None,
    ):
        task = start_mindmate_seminar_idle_monitor()
        try:
            again = start_mindmate_seminar_idle_monitor()
            assert again is task
        finally:
            await stop_mindmate_seminar_idle_monitor()
    assert task.done()
    assert not task.cancelled()
