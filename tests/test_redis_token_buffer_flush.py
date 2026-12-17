"""Token buffer flush: bad rows are isolated, outages keep the batch."""

import asyncio
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import AsyncMock, MagicMock, call

import pytest
from redis.exceptions import ResponseError
from sqlalchemy.exc import DataError, OperationalError, ProgrammingError

from services.redis import redis_token_buffer
from services.redis.redis_token_buffer import RedisTokenBuffer

BAD_USER = 13


class _Savepoint:
    """Rolls back the rows a failed block inserted, like ``begin_nested``."""

    def __init__(self, session: "_FakeSession") -> None:
        self.session = session
        self.mark = 0

    async def __aenter__(self) -> None:
        self.mark = len(self.session.pending)

    async def __aexit__(self, exc_type: Any, *_exc: Any) -> bool:
        if exc_type is not None:
            del self.session.pending[self.mark :]
        return False


class _FakeSession:
    """Async session double that rejects rows for ``BAD_USER``."""

    def __init__(self, *, down: bool = False) -> None:
        self.down = down
        self.pending: list[dict] = []
        self.committed: list[dict] = []

    def begin_nested(self) -> _Savepoint:
        """Open a savepoint."""
        return _Savepoint(self)

    async def execute(self, stmt: Any, rows: list[dict]) -> MagicMock:
        """Emulate ON CONFLICT DO NOTHING RETURNING, including nullable fallback IDs."""
        if self.down:
            raise OperationalError("INSERT", {}, Exception("connection refused"))
        if any(row["user_id"] == BAD_USER for row in rows):
            raise DataError("INSERT", {}, Exception("value out of range"))
        assert "ON CONFLICT (stream_entry_id) DO NOTHING RETURNING" in str(stmt)
        seen = {row["stream_entry_id"] for row in self.committed}
        inserted = [row for row in rows if row["stream_entry_id"] is None or row["stream_entry_id"] not in seen]
        self.pending.extend(inserted)
        result = MagicMock()
        result.scalars.return_value = [row["stream_entry_id"] for row in inserted]
        return result

    async def commit(self) -> None:
        """Commit pending rows."""
        self.committed.extend(self.pending)
        self.pending = []

    async def rollback(self) -> None:
        """Drop pending rows."""
        self.pending = []


async def _noop(*_args: Any, **_kwargs: Any) -> None:
    return None


def _buffer(monkeypatch: pytest.MonkeyPatch, session: _FakeSession) -> RedisTokenBuffer:
    @asynccontextmanager
    async def _session():
        try:
            yield session
        finally:
            await session.rollback()

    monkeypatch.setattr(redis_token_buffer, "is_redis_available", lambda: False)
    monkeypatch.setattr(redis_token_buffer, "check_disk_space", lambda required_mb: True)
    monkeypatch.setattr(redis_token_buffer, "system_rls_session", _session)
    monkeypatch.setattr(redis_token_buffer, "record_tracked_daily_tokens", _noop)
    monkeypatch.setattr(redis_token_buffer, "compute_and_upsert_user_usage_stats_async", _noop)
    monkeypatch.setenv("TOKEN_TRACKER_ENABLED", "true")
    buffer = RedisTokenBuffer()
    monkeypatch.setattr(buffer, "_ensure_worker_started", lambda: None)
    return buffer


async def _track(buffer: RedisTokenBuffer, *user_ids: int) -> None:
    for user_id in user_ids:
        assert await buffer.track_usage("qwen", 10, 5, user_id=user_id)


def _stream(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    redis = MagicMock()
    redis.xautoclaim = AsyncMock(return_value=["0-0", [], []])
    redis.xgroup_create = AsyncMock()
    redis.xreadgroup = AsyncMock(return_value=[])
    redis.xlen = AsyncMock(return_value=0)
    redis.hgetall = AsyncMock(return_value={})
    pipe = redis.pipeline.return_value
    pipe.__aenter__.return_value = pipe
    pipe.execute = AsyncMock()
    monkeypatch.setattr(redis_token_buffer, "is_redis_available", lambda: True)
    monkeypatch.setattr(redis_token_buffer, "get_async_redis", lambda: redis)
    return redis


@pytest.mark.asyncio
async def test_one_bad_row_does_not_block_the_batch(monkeypatch: pytest.MonkeyPatch) -> None:
    """Good rows commit; the rejected fallback row is counted as dropped."""
    session = _FakeSession()
    buffer = _buffer(monkeypatch, session)
    await _track(buffer, 1, BAD_USER, 2)

    await buffer.flush()

    assert sorted(row["user_id"] for row in session.committed) == [1, 2]
    stats = await buffer.get_stats()
    assert stats["total_written"] == 2
    assert stats["total_dropped"] == 1
    assert stats["buffer_size"] == 0


@pytest.mark.asyncio
async def test_database_outage_keeps_the_batch(monkeypatch: pytest.MonkeyPatch) -> None:
    """A connection failure rejects nothing; every record waits for the next flush."""
    session = _FakeSession(down=True)
    buffer = _buffer(monkeypatch, session)
    await _track(buffer, 1, 2)

    await buffer.flush()

    assert not session.committed
    stats = await buffer.get_stats()
    assert stats["total_dropped"] == 0
    assert stats["buffer_size"] == 2


@pytest.mark.asyncio
async def test_fallback_rows_get_a_datetime_created_at(monkeypatch: pytest.MonkeyPatch) -> None:
    """Records buffered as ISO text reach the insert as datetimes."""
    session = _FakeSession()
    buffer = _buffer(monkeypatch, session)
    await _track(buffer, 1)

    await buffer.flush()

    row = session.committed[0]
    assert not isinstance(row["created_at"], str)
    assert row["stream_entry_id"] is None


@pytest.mark.asyncio
async def test_fallback_survives_session_open_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """Failure before the insert must also return the batch to memory."""
    session = _FakeSession()
    buffer = _buffer(monkeypatch, session)
    await _track(buffer, 1, 2)
    with monkeypatch.context() as temporary:
        temporary.setattr(redis_token_buffer, "system_rls_session", MagicMock(side_effect=RuntimeError("offline")))
        await buffer.flush()
    assert (await buffer.get_stats())["buffer_size"] == 2
    await buffer.flush()
    assert [row["user_id"] for row in session.committed] == [1, 2]


@pytest.mark.asyncio
@pytest.mark.parametrize("after_commit", [False, True])
async def test_fallback_cancellation_boundary(monkeypatch: pytest.MonkeyPatch, after_commit: bool) -> None:
    """Before commit cancellation restores the batch; after commit it must not replay."""
    session = _FakeSession()
    buffer = _buffer(monkeypatch, session)
    await _track(buffer, 1, 2)
    with monkeypatch.context() as temporary:
        cancel = AsyncMock(side_effect=asyncio.CancelledError)
        if after_commit:
            temporary.setattr(redis_token_buffer, "compute_and_upsert_user_usage_stats_async", cancel)
        else:
            temporary.setattr(session, "commit", cancel)
        with pytest.raises(asyncio.CancelledError):
            await buffer.flush()
    await buffer.flush()
    assert [row["user_id"] for row in session.committed] == [1, 2]


@pytest.mark.asyncio
async def test_schema_error_does_not_reject_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing database object is a deployment issue, not bad input."""
    session = _FakeSession()
    buffer = _buffer(monkeypatch, session)
    redis = _stream(monkeypatch)
    redis.xreadgroup.return_value = [["tokens:stream", [("1-0", {"data": '{"user_id":1}'})]]]
    execute = AsyncMock(side_effect=ProgrammingError("INSERT", {}, Exception("missing index")))
    monkeypatch.setattr(session, "execute", execute)
    await buffer.flush()
    execute.assert_awaited_once()
    redis.pipeline.assert_not_called()
    assert not session.committed


@pytest.mark.asyncio
@pytest.mark.parametrize("response", ["resp2", "resp3", "unified", "bytes"])
async def test_missing_group_recovers_and_replays_are_not_counted(
    monkeypatch: pytest.MonkeyPatch, response: str
) -> None:
    """Bootstrap after Redis recovery, continue the PEL cursor and ACK even a duplicate."""
    session = _FakeSession()
    buffer = _buffer(monkeypatch, session)
    redis = _stream(monkeypatch)
    entries = [("1-0", {"data": '{"user_id":1,"total_tokens":15}'})]
    replies = {
        "resp2": [["tokens:stream", entries]],
        "resp3": {"tokens:stream": [entries]},
        "unified": {"tokens:stream": entries},
        "bytes": {b"tokens:stream": [(b"1-0", {b"data": b'{"user_id":1,"total_tokens":15}'})]},
    }
    redis.xautoclaim.side_effect = [
        ResponseError("NOGROUP No such consumer group"),
        ["1-0", [], []],
        ["0-0", entries, []],
        ["0-0", [], []],
    ]
    redis.xreadgroup.side_effect = [replies[response], [], []]
    await buffer.flush()
    redis.xgroup_create.assert_awaited_once_with("tokens:stream", "token_flush_workers", id="0", mkstream=True)
    assert redis.xautoclaim.await_args_list[2].kwargs["start_id"] == "1-0"
    assert len(session.committed) == 1
    assert (await buffer.get_stats())["total_written"] == 1
    pipe = redis.pipeline.return_value
    assert pipe.xack.call_args_list == [call("tokens:stream", "token_flush_workers", "1-0")] * 2


@pytest.mark.asyncio
async def test_bad_stream_payload_stays_pending_when_dead_letter_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Invalid or missing data cannot create empty usage rows or ACK before dead-letter success."""
    session = _FakeSession()
    buffer = _buffer(monkeypatch, session)
    redis = _stream(monkeypatch)
    entries = [("1-0", {}), ("2-0", {"data": "[]"}), ("3-0", {"data": '{"user_id":1}'})]
    redis.xreadgroup.side_effect = [[["tokens:stream", entries]], []]
    pipe = redis.pipeline.return_value
    pipe.execute.side_effect = [ResponseError("write failed"), [], []]
    await buffer.flush()
    assert [row["stream_entry_id"] for row in session.committed] == ["3-0"]
    assert pipe.xadd.call_count == 2
    pipe.xack.assert_called_once_with("tokens:stream", "token_flush_workers", "3-0")
