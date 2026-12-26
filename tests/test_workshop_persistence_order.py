"""Failure and race coverage for Redis workshop snapshots and PostgreSQL commits."""

import asyncio
import time
from contextlib import nullcontext
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from services.online_collab.core import online_collab_idle_monitor as idle
from services.online_collab.core import online_collab_stop as stop
from services.online_collab.redis import online_collab_redis_keys as keys
from services.online_collab.redis import online_collab_redis_locks as locks
from services.online_collab.redis import online_collab_redis_scripts as scripts
from services.online_collab.spec import online_collab_live_flush as timers
from services.online_collab.spec import online_collab_live_spec_ops as live
from services.online_collab.spec import online_collab_live_spec_persist as persist
from services.online_collab.spec.online_collab_live_spec_json import json_seed_live_spec
from tests.isolated_redis import isolated_redis

CODE = "ABC-234"
DIAGRAM = "diagram-1"
DIRTY = keys.live_changed_keys_key(CODE)
SEQUENCE = keys.snapshot_seq_key(CODE)
BINDING = keys.code_to_diagram_key(CODE)
ACTIVE = keys.session_key(CODE)
FENCE = keys.session_closing_key(CODE)


def _database() -> AsyncMock:
    db = AsyncMock()
    row = MagicMock()
    row.scalar.return_value = True
    row.scalar_one_or_none.return_value = 7
    db.execute.return_value = row
    db.scalar.return_value = 7
    return db


@pytest.mark.asyncio
@pytest.mark.parametrize("commit_fails", [True, False])
async def test_idle_teardown_is_strictly_after_commit(commit_fails: bool) -> None:
    """Redis teardown must not precede a commit or turn a successful commit into failure."""
    db, manager, cache = _database(), AsyncMock(), AsyncMock()
    events: list[str] = []

    async def commit() -> None:
        events.append("commit")
        if commit_fails:
            raise SQLAlchemyError("commit failed")

    async def destroy(*_args, **_kwargs) -> bool:
        events.append("destroy")
        return False

    db.commit.side_effect = commit
    manager.destroy_session.side_effect = destroy
    async with isolated_redis() as redis:
        await redis.set(ACTIVE, "active", ex=60)
        await redis.set(BINDING, DIAGRAM, ex=60)
        await redis.set(SEQUENCE, "7", ex=60)
        with (
            patch.object(stop, "get_async_redis", return_value=redis),
            patch.object(stop, "system_rls_session", return_value=nullcontext(db)),
            patch.object(stop, "get_online_collab_manager", return_value=manager),
            patch.object(stop, "get_diagram_cache", return_value=cache),
            patch.object(stop, "broadcast_workshop_session_closing", AsyncMock()),
            patch.object(stop, "broadcast_workshop_session_ended", AsyncMock(side_effect=RedisError("offline"))),
            patch.object(stop, "flush_live_spec_to_db_in_session", AsyncMock(return_value=True)),
        ):
            result = await stop.stop_online_collab_for_room_idle_impl(DIAGRAM, CODE)
        assert result is not commit_fails
        if commit_fails:
            assert events == ["commit"]
            assert await redis.get(ACTIVE) and not await redis.get(FENCE)
            assert await redis.ttl(ACTIVE) <= 60 < await redis.ttl(SEQUENCE)
            assert await redis.get(BINDING) == DIAGRAM
            db.rollback.assert_awaited_once()
            cache.invalidate_diagram_for_owner_and_grantees.assert_not_awaited()
        else:
            assert events == ["commit", "destroy"]
            assert not await redis.exists(ACTIVE)
            db.rollback.assert_not_awaited()
            cache.invalidate_diagram_for_owner_and_grantees.assert_awaited_once_with(7, DIAGRAM)


@pytest.mark.asyncio
async def test_idle_failure_stays_scheduled() -> None:
    """The time-limited kick lease backs off retries without removing the room."""
    manager = AsyncMock()
    manager.stop_online_collab_for_room_idle.return_value = False
    async with isolated_redis() as redis:
        await redis.execute_command("ZADD", keys.idle_scores_key(), 1, CODE)
        with (
            patch.object(idle, "get_async_redis", return_value=redis),
            patch.object(idle, "broadcast_workshop_room_idle_shutdown", AsyncMock()),
        ):
            await idle.destroy_and_stop_db_for_idle(manager, CODE, DIAGRAM, "expired")
        assert await redis.execute_command("ZSCORE", keys.idle_scores_key(), CODE) == 1


@pytest.mark.asyncio
async def test_join_rejects_expired_or_closing_rooms_with_retained_bindings() -> None:
    """Persistence retention must not grant additional participant time."""
    async with isolated_redis() as redis:
        await redis.set(BINDING, DIAGRAM)
        participant = keys.participants_key(CODE)

        async def join() -> int:
            return await scripts.evalsha_with_reload(
                redis,
                scripts.JOIN_CAP_SCRIPT_NAME,
                4,
                participant,
                ACTIVE,
                FENCE,
                BINDING,
                "7",
                "20",
                "60",
                "100",
                DIAGRAM,
            )

        assert await join() == -2
        await redis.set(ACTIVE, "active")
        await redis.set(FENCE, "closing")
        assert await join() == -2
        assert not await redis.exists(participant)
        await redis.delete(FENCE)
        assert await join() == 0


@pytest.mark.asyncio
async def test_edit_during_debounced_save_schedules_a_successor() -> None:
    """The first save cannot swallow the last edit or be cancelled by its successor."""
    started, successor, finished = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def flush(_code: str, _diagram_id: str) -> bool:
        if not started.is_set():
            started.set()
            await successor.wait()
            finished.set()
        else:
            successor.set()
        return True

    async with isolated_redis() as redis:
        await redis.set(keys.live_last_db_flush_key(CODE), str(time.time()))
        with (
            patch.object(timers, "get_async_redis", return_value=redis),
            patch.object(timers, "LIVE_FLUSH_DEBOUNCE_SEC", 0),
            patch.object(timers, "flush_live_spec_to_db", flush),
        ):
            try:
                async with asyncio.timeout(3):
                    await timers.schedule_live_spec_db_flush(CODE, DIAGRAM)
                    await started.wait()
                    await timers.schedule_live_spec_db_flush(CODE, DIAGRAM)
                    await finished.wait()
            finally:
                await timers.cancel_all_pending_live_spec_db_flushes()


@pytest.mark.asyncio
async def test_unbound_live_document_prevents_cleanup() -> None:
    """A missing reverse mapping is not proof that the document has been saved."""
    async with isolated_redis() as redis:
        await redis.set(keys.live_spec_key(CODE), "remaining data")
        db = _database()
        assert not await live.flush_live_spec_to_db_in_session(db, redis, CODE, DIAGRAM)
        db.execute.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("sequence", [None, 7])
async def test_expired_clean_snapshot_does_not_rewrite_spec(sequence: int | None) -> None:
    """Neither an untouched seed nor a retained, acknowledged edit is a pending full save."""
    db = _database()
    async with isolated_redis(redisjson=True) as redis:
        await redis.set(BINDING, DIAGRAM)
        await redis.set(ACTIVE, "active")
        await json_seed_live_spec(redis, CODE, DIAGRAM, {"v": 1, "nodes": []}, 120)
        if sequence is not None:
            await redis.set(SEQUENCE, sequence)
        await redis.delete(ACTIVE)
        assert await live.flush_live_spec_to_db_in_session(db, redis, CODE, DIAGRAM)
        db.scalar.assert_awaited_once()
        assert not any("UPDATE diagrams" in str(call.args[0]) for call in db.execute.await_args_list)


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario", ["busy", "rollback", "concurrent", "timestamp", "stale"])
async def test_dirty_set_is_acknowledged_only_for_committed_sequence(scenario: str) -> None:
    """No pre-commit DEL; a newer sequence protects even a second edit of the same field."""
    db, cache = _database(), AsyncMock()
    async with isolated_redis(redisjson=True) as redis:
        await redis.set(BINDING, DIAGRAM)
        await redis.set(ACTIVE, "active")
        await json_seed_live_spec(redis, CODE, DIAGRAM, {"v": 1, "nodes": []}, 120)
        await redis.set(SEQUENCE, 1)
        await redis.execute_command("SADD", DIRTY, "nodes")

        async def commit() -> None:
            assert await redis.exists(DIRTY)
            if scenario == "rollback":
                raise SQLAlchemyError("cannot commit")
            if scenario == "concurrent":
                await redis.incr(SEQUENCE)
                await redis.execute_command("SADD", DIRTY, "nodes", "connections")

        db.commit.side_effect = commit
        db.execute.return_value.scalar.return_value = scenario != "busy"
        db.scalar.return_value = None if scenario == "stale" else 7
        with (
            patch.object(persist, "get_async_redis", return_value=redis),
            patch.object(persist, "system_rls_session", return_value=nullcontext(db)),
            patch.object(persist, "get_diagram_cache", return_value=cache),
            patch.object(persist, "mark_live_spec_db_flushed", AsyncMock(side_effect=RedisError("offline"))),
            patch.object(persist, "record_exception"),
            patch.object(persist, "tdigest_record_latency", AsyncMock()),
        ):
            saved = await live.flush_live_spec_to_db(CODE, DIAGRAM)
        if scenario in {"busy", "rollback", "stale"}:
            assert not saved
            db.rollback.assert_awaited_once()
            cache.invalidate_diagram_for_owner_and_grantees.assert_not_awaited()
        else:
            assert saved
            db.rollback.assert_not_awaited()
            cache.invalidate_diagram_for_owner_and_grantees.assert_awaited_once_with(7, DIAGRAM)
        assert bool(await redis.exists(DIRTY)) == (scenario != "timestamp")
        if scenario == "concurrent":
            assert await redis.execute_command("SMEMBERS", DIRTY) == {"nodes", "connections"}


@pytest.mark.asyncio
async def test_redisjson_does_not_overwrite_a_seed_or_accept_edits_after_close(monkeypatch) -> None:
    """Both the FCALL and transactional fallback check the active room at the point of mutation."""
    async with isolated_redis(redisjson=True) as redis:
        monkeypatch.setattr(locks, "_FUNCTIONS_LOADED_CELL", [None])
        monkeypatch.delenv("COLLAB_DISABLE_REDIS_FUNCTIONS", raising=False)
        assert await locks.ensure_online_collab_functions_loaded(redis)
        await redis.set(ACTIVE, "active", ex=60)
        await redis.set(BINDING, DIAGRAM, ex=60)
        first = {"v": 1, "nodes": [], "connections": []}
        assert await json_seed_live_spec(redis, CODE, DIAGRAM, first, 60) == first
        assert await json_seed_live_spec(redis, CODE, DIAGRAM, {"v": 99}, 60) == first
        nodes = [{"id": "node-1", "text": "saved"}]
        assert await live.mutate_live_spec_after_ws_update(redis, CODE, DIAGRAM, 60, nodes=nodes)
        assert await redis.ttl(SEQUENCE) > 3600
        await redis.set(FENCE, "stopping")
        with pytest.raises(RedisError, match="no longer writable"):
            await live.mutate_live_spec_after_ws_update(redis, CODE, DIAGRAM, 60, nodes=nodes)
        assert not await live.mutate_live_spec_after_ws_update(redis, CODE, DIAGRAM, 60, spec=first)
        await redis.delete(FENCE, ACTIVE)
        assert not await live.mutate_live_spec_after_ws_update(redis, CODE, DIAGRAM, 60, spec=first)
        assert await redis.get(SEQUENCE) == "1"
