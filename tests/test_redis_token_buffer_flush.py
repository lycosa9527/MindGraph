"""Token buffer flush: bad rows are isolated, outages keep the batch."""

from contextlib import asynccontextmanager
from typing import Any

import pytest
from sqlalchemy.exc import DataError, OperationalError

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

    async def execute(self, _stmt: Any, rows: list[dict]) -> None:
        """Insert rows or fail the way PostgreSQL would."""
        if self.down:
            raise OperationalError("INSERT", {}, Exception("connection refused"))
        if any(row["user_id"] == BAD_USER for row in rows):
            raise DataError("INSERT", {}, Exception("value out of range"))
        self.pending.extend(rows)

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
        yield session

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
