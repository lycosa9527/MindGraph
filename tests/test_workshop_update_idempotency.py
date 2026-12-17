"""Workshop operation retries against a disposable, socket-only Redis."""

import asyncio
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest
from redis.exceptions import RedisError

from routers.api import workshop_ws_handlers_update as handler
from services.online_collab.redis import online_collab_redis_keys as keys
from services.online_collab.redis import online_collab_redis_locks as locks
from services.online_collab.redis.online_collab_client_op import ClientOpReservation, reserve_client_op
from services.online_collab.redis.online_collab_redis_keys import client_op_dedupe_key
from services.online_collab.spec import online_collab_live_spec_ops as live
from services.online_collab.spec.online_collab_live_spec_json import json_seed_live_spec
from tests.isolated_redis import isolated_redis

_MESSAGE = {
    "type": "update",
    "diagram_id": "diagram-1",
    "client_op_id": "op-1",
    "nodes": [{"id": "n1", "text": "edited"}],
}
_KEY = client_op_dedupe_key("ROOM", 42, "op-1")


class _Workshop:
    """Isolate the real update handler from network, PostgreSQL and other workers."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, redis: Any) -> None:
        self.send = AsyncMock()
        self.ctx = SimpleNamespace(
            code="ROOM",
            diagram_id="diagram-1",
            user=SimpleNamespace(id=42),
            handle=None,
            websocket=SimpleNamespace(send_json=self.send),
        )
        self.merge = AsyncMock(return_value={"v": 7, "__seq__": 11})
        self.read = AsyncMock(return_value={"v": 99})
        self.flush = AsyncMock()
        self.broadcast = AsyncMock(return_value=True)
        manager = SimpleNamespace(refresh_participant_ttl=AsyncMock(), touch_activity=AsyncMock())
        monkeypatch.setattr(handler, "get_online_collab_manager", lambda: manager)
        monkeypatch.setattr(handler, "get_async_redis", lambda: redis)
        monkeypatch.setattr(handler, "is_ws_fanout_enabled", lambda: False)
        monkeypatch.setattr(handler, "workshop_session_is_closing", AsyncMock(return_value=False))
        monkeypatch.setattr(handler, "get_online_collab_redis_ttl_seconds", AsyncMock(return_value=600))
        monkeypatch.setattr(handler, "acquire_room_write_lock", AsyncMock(return_value=None))
        monkeypatch.setattr(handler, "mutate_live_spec_after_ws_update", self.merge)
        monkeypatch.setattr(handler, "read_live_spec", self.read)
        monkeypatch.setattr(handler, "schedule_live_spec_db_flush", self.flush)
        monkeypatch.setattr(handler, "broadcast_to_others", self.broadcast)
        monkeypatch.setattr(handler, "topk_record_room_activity", AsyncMock())
        monkeypatch.setattr(handler, "topk_record_user_activity", AsyncMock())
        monkeypatch.setattr(handler, "record_ws_update_latency", Mock())
        monkeypatch.setattr(handler, "record_ws_update_semaphore_wait_ms", Mock())
        monkeypatch.setattr(handler, "record_ws_live_spec_merge_failure", Mock())

    async def update(self) -> dict[str, Any]:
        """Send one frame and retrieve the resulting response."""
        before = self.send.await_count
        await handler.handle_update(self.ctx, dict(_MESSAGE))
        assert self.send.await_count > before
        return self.send.await_args_list[-1].args[0]


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.parametrize("failure", [None, TimeoutError(), RedisError("merge failed")])
async def test_failed_merge_releases_op_for_retry(monkeypatch: pytest.MonkeyPatch, failure: Exception | None) -> None:
    """A pre-existing live document is not proof that this edit succeeded."""
    async with isolated_redis() as redis:
        room = _Workshop(monkeypatch, redis)
        room.merge.side_effect = [failure, {"v": 8, "__seq__": 12}]
        error = await room.update()
        assert error["type"] == "error" and error["client_op_id"] == "op-1"
        assert await redis.get(_KEY) is None
        room.flush.assert_not_awaited()
        room.broadcast.assert_not_awaited()

        ack = await room.update()
        assert ack == {
            "type": "update_ack",
            "client_op_id": "op-1",
            "version": 8,
            "seq": 12,
            "ws_msg_id": room.broadcast.await_args_list[0].args[2]["ws_msg_id"],
        }
        assert await room.update() == ack
        assert room.merge.await_count == 2
        room.flush.assert_awaited_once()
        room.broadcast.assert_awaited_once()
        room.read.assert_not_awaited()
        assert 0 < await redis.ttl(_KEY) <= 120


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.parametrize("use_fcall", [True, False])
@pytest.mark.parametrize("outcome", ["lost_reply", "cancelled", "success"])
async def test_real_mutation_consumes_reservation(
    monkeypatch: pytest.MonkeyPatch, use_fcall: bool, outcome: str
) -> None:
    """Lose the response after Redis changed the document, then reconnect using the same ID."""
    async with isolated_redis(redisjson=True) as redis:
        room = _Workshop(monkeypatch, redis)
        room.merge.side_effect = live.mutate_live_spec_after_ws_update
        monkeypatch.setattr(locks, "_FUNCTIONS_LOADED_CELL", [None])
        monkeypatch.setenv("COLLAB_DISABLE_REDIS_FUNCTIONS", "0" if use_fcall else "1")
        assert await locks.ensure_online_collab_functions_loaded(redis) == use_fcall
        await redis.set(keys.session_key("ROOM"), "active")
        await redis.set(keys.code_to_diagram_key("ROOM"), "diagram-1")
        seed = {"v": 1, "nodes": [], "connections": []}
        assert await json_seed_live_spec(redis, "ROOM", "diagram-1", seed, 600) == seed

        if outcome == "cancelled":
            monkeypatch.setattr(live, "mark_live_spec_collab_activity", AsyncMock(side_effect=asyncio.CancelledError))
            with pytest.raises(asyncio.CancelledError):
                await room.update()
        elif outcome == "lost_reply":
            if use_fcall:
                execute = redis.execute_command

                async def lose_fcall_reply(*args: Any, **kwargs: Any) -> Any:
                    result = await execute(*args, **kwargs)
                    if args[0] == "FCALL":
                        raise TimeoutError("lost FCALL reply")
                    return result

                monkeypatch.setattr(redis, "execute_command", lose_fcall_reply)
            else:
                pipeline = redis.pipeline

                def lose_exec_reply(**kwargs: Any) -> Any:
                    pipe = pipeline(**kwargs)
                    run = pipe.execute

                    async def commit_then_disconnect() -> None:
                        await run()
                        raise RedisError("lost EXEC reply")

                    if kwargs["transaction"]:
                        monkeypatch.setattr(pipe, "execute", commit_then_disconnect)
                    return pipe

                monkeypatch.setattr(redis, "pipeline", lose_exec_reply)
            assert (await room.update())["code"] == "update_rejected"
        else:
            ack = await room.update()
            assert ack["type"] == "update_ack" and ack["seq"] == 1 and ack["version"] == 2
            assert await room.update() == ack
            room.broadcast.assert_awaited_once()

        if outcome != "success":
            assert (await room.update())["code"] == "update_rejected"
            room.broadcast.assert_not_awaited()
        room.merge.assert_awaited_once()
        room.flush.assert_awaited_once()
        assert 0 < await redis.ttl(_KEY) <= 120
        assert await redis.get(keys.snapshot_seq_key("ROOM")) == "1"
        assert await redis.execute_command("SMEMBERS", keys.live_changed_keys_key("ROOM")) == {"nodes"}


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.parametrize("use_fcall", [True, False])
async def test_delayed_mutation_cannot_use_released_reservation(
    monkeypatch: pytest.MonkeyPatch, use_fcall: bool
) -> None:
    """If cleanup wins the race with a delayed Redis write, the late attempt must abort."""
    async with isolated_redis(redisjson=True) as redis:
        monkeypatch.setattr(locks, "_FUNCTIONS_LOADED_CELL", [None])
        monkeypatch.setenv("COLLAB_DISABLE_REDIS_FUNCTIONS", "0" if use_fcall else "1")
        await redis.set(keys.session_key("ROOM"), "active")
        await redis.set(keys.code_to_diagram_key("ROOM"), "diagram-1")
        await json_seed_live_spec(redis, "ROOM", "diagram-1", {"v": 1, "nodes": [], "connections": []}, 600)
        old = await reserve_client_op(redis, "ROOM", 42, "op-1")
        assert isinstance(old, ClientOpReservation) and await old.finish(redis, None)
        current = await reserve_client_op(redis, "ROOM", 42, "op-1")
        assert isinstance(current, ClientOpReservation)
        delayed = live.mutate_live_spec_after_ws_update(
            redis, "ROOM", "diagram-1", 600, nodes=_MESSAGE["nodes"], reservation=old
        )
        if use_fcall:
            with pytest.raises(RedisError, match="no longer reserved"):
                await delayed
        else:
            assert await delayed is None
        assert await redis.get(_KEY) == current.token
        assert not await redis.exists(keys.snapshot_seq_key("ROOM"))


@pytest.mark.asyncio
@pytest.mark.integration
async def test_pending_attempt_is_not_an_ack(monkeypatch: pytest.MonkeyPatch) -> None:
    """Race a reconnect against the first worker, then replay its exact ACK."""
    started, resume = asyncio.Event(), asyncio.Event()

    async def blocked_merge(*_args: Any, **_kwargs: Any) -> dict[str, int]:
        started.set()
        await resume.wait()
        return {"v": 7, "__seq__": 11}

    async with isolated_redis() as redis:
        room = _Workshop(monkeypatch, redis)
        room.merge.side_effect = blocked_merge
        async with asyncio.TaskGroup() as group:
            first = group.create_task(room.update())
            await asyncio.wait_for(started.wait(), timeout=2)
            pending = await redis.get(_KEY)
            assert pending and 0 < await redis.ttl(_KEY) <= 120
            reply = await room.update()
            assert reply["type"] == "error" and reply["code"] == "update_rejected"
            assert reply["client_op_id"] == "op-1"
            assert await redis.get(_KEY) == pending
            room.broadcast.assert_not_awaited()
            resume.set()
        assert first.result()["type"] == "update_ack"
        assert await room.update() == first.result()
        room.merge.assert_awaited_once()
        room.broadcast.assert_awaited_once()
        room.flush.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.integration
async def test_disconnect_during_ack_replays_original_response(monkeypatch: pytest.MonkeyPatch) -> None:
    """A lost ACK does not repeat the merge, broadcast or flush on reconnect."""
    async with isolated_redis() as redis:
        room = _Workshop(monkeypatch, redis)
        room.send.side_effect = [ConnectionError("disconnected"), None]
        with pytest.raises(ConnectionError, match="disconnected"):
            await room.update()
        lost_ack = room.send.await_args_list[0].args[0]
        assert lost_ack["type"] == "update_ack"
        assert await room.update() == lost_ack
        room.merge.assert_awaited_once()
        room.broadcast.assert_awaited_once()
        room.flush.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.integration
async def test_cancelled_merge_releases_reservation(monkeypatch: pytest.MonkeyPatch) -> None:
    """Cancellation propagates without leaving an apparently applied edit."""
    async with isolated_redis() as redis:
        room = _Workshop(monkeypatch, redis)
        room.merge.side_effect = asyncio.CancelledError
        with pytest.raises(asyncio.CancelledError):
            await room.update()
        assert await redis.get(_KEY) is None
        room.send.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.parametrize("stage", ["flush", "broadcast", "complete"])
async def test_post_merge_failure_does_not_repeat_or_ack(monkeypatch: pytest.MonkeyPatch, stage: str) -> None:
    """Once mutation succeeded, do not reapply or invent success after delivery failures."""
    async with isolated_redis() as redis:
        room = _Workshop(monkeypatch, redis)
        if stage == "flush":
            room.flush.side_effect = TimeoutError()
        elif stage == "broadcast":
            room.broadcast.return_value = False
        else:
            monkeypatch.setattr(redis, "eval", AsyncMock(side_effect=RedisError("completion failed")))

        first = await room.update()
        assert first["type"] == "error" and first["client_op_id"] == "op-1"
        if stage == "broadcast":
            assert first["code"] == "broadcast_failed"
        assert (await room.update())["type"] == "error"
        room.merge.assert_awaited_once()
        room.flush.assert_awaited_once()
        assert room.broadcast.await_count == (0 if stage == "flush" else 1)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_stale_worker_cannot_delete_or_complete_replacement() -> None:
    """Simulate expiry and reassignment before the first worker returns."""
    async with isolated_redis() as redis:
        stale = await reserve_client_op(redis, "ROOM", 42, "op-1")
        assert isinstance(stale, ClientOpReservation)
        await redis.delete(_KEY)
        owner = await reserve_client_op(redis, "ROOM", 42, "op-1")
        assert isinstance(owner, ClientOpReservation)
        ack = {"type": "update_ack", "client_op_id": "op-1", "ws_msg_id": "new"}
        assert not await stale.finish(redis, None)
        assert not await stale.finish(redis, {**ack, "ws_msg_id": "stale"})
        assert await redis.get(_KEY) == owner.token
        assert await owner.finish(redis, ack)
        assert not await stale.finish(redis, None)
        assert await reserve_client_op(redis, "ROOM", 42, "op-1") == ack


@pytest.mark.asyncio
@pytest.mark.parametrize("marker", [b"1", None, "applied:{}", "applied:invalid"])
async def test_unconfirmed_marker_is_never_replayed(monkeypatch: pytest.MonkeyPatch, marker: object) -> None:
    """Legacy, disappearing and invalid markers are not successful merges."""
    redis = AsyncMock()
    redis.set.return_value = False
    redis.get.return_value = marker
    room = _Workshop(monkeypatch, redis)
    reply = await room.update()
    assert reply["type"] == "error" and reply["client_op_id"] == "op-1"
    room.merge.assert_not_awaited()
    room.read.assert_not_awaited()
    redis.eval.assert_not_awaited()


@pytest.mark.asyncio
async def test_reservation_failure_blocks_only_identified_edits(monkeypatch: pytest.MonkeyPatch) -> None:
    """An unavailable reservation must not cause a blind mutation; legacy clients still work."""
    redis = AsyncMock()
    redis.set.side_effect = TimeoutError()
    room = _Workshop(monkeypatch, redis)
    assert (await room.update())["type"] == "error"
    room.merge.assert_not_awaited()
    await handler.handle_update(room.ctx, {key: value for key, value in _MESSAGE.items() if key != "client_op_id"})
    reply = room.send.await_args_list[-1].args[0]
    assert reply["type"] == "update_ack" and "client_op_id" not in reply
    room.merge.assert_awaited_once()
    redis.set.assert_awaited_once()
    redis.eval.assert_not_awaited()
