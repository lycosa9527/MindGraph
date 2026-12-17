"""Canvas remote queue: glasses push, the open editor drains."""

import pytest

from services.learning_space.glasses_contract import REMOTE_DISPLAY, normalize_remote_action
from services.learning_space.glasses_remote import (
    MAX_QUEUED,
    push_remote_action,
    remote_key,
    take_remote_actions,
)


class _FakePipeline:
    """Queues commands and applies them together on ``execute``, like MULTI/EXEC."""

    def __init__(self, redis: "_FakeRedis") -> None:
        self.redis = redis
        self.queued: list[tuple[str, tuple]] = []

    async def __aenter__(self) -> "_FakePipeline":
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        return False

    def rpush(self, *args: object) -> None:
        """Queue RPUSH."""
        self.queued.append(("rpush", args))

    def ltrim(self, *args: object) -> None:
        """Queue LTRIM."""
        self.queued.append(("ltrim", args))

    def expire(self, *args: object) -> None:
        """Queue EXPIRE."""
        self.queued.append(("expire", args))

    async def execute(self) -> None:
        """Apply the queued commands in order."""
        for name, args in self.queued:
            getattr(self.redis, f"apply_{name}")(*args)


class _FakeRedis:
    """List operations the remote queue uses."""

    def __init__(self) -> None:
        self.lists: dict[str, list[str]] = {}
        self.ttl: dict[str, int] = {}

    def pipeline(self, transaction: bool) -> _FakePipeline:
        """Open a MULTI/EXEC pipeline."""
        assert transaction is True
        return _FakePipeline(self)

    def apply_rpush(self, key: str, value: str) -> None:
        """Append one action."""
        self.lists.setdefault(key, []).append(value)

    def apply_ltrim(self, key: str, start: int, end: int) -> None:
        """Keep the inclusive slice, with Redis-style negative indexes."""
        row = self.lists.get(key, [])
        count = len(row)
        begin = start + count if start < 0 else start
        finish = end + count if end < 0 else end
        self.lists[key] = row[max(0, begin) : finish + 1]

    def apply_expire(self, key: str, seconds: int) -> None:
        """Record the TTL the queue sets."""
        self.ttl[key] = seconds

    def stored(self, key: str) -> list[str] | list[bytes]:
        """The raw list values."""
        return list(self.lists.get(key, []))

    async def lpop(self, key: str, count: int) -> list[str] | list[bytes] | None:
        """Pop up to ``count`` values from the head; None when the list is empty."""
        raw = self.stored(key)
        if not raw:
            return None
        self.lists[key] = self.lists[key][count:]
        return raw[:count]


@pytest.mark.asyncio
async def test_unknown_remote_action_is_rejected() -> None:
    """Only the pad's seven nudges are queued."""
    assert normalize_remote_action("zoom_in") == "zoom_in"
    assert normalize_remote_action(" delete ") == ""
    assert await push_remote_action(_FakeRedis(), 4, "spin") is False


@pytest.mark.asyncio
async def test_queue_keeps_order_and_clears_on_drain() -> None:
    """The editor applies the oldest nudge first, then the list is gone."""
    redis = _FakeRedis()
    assert await push_remote_action(redis, 7, "pan_left") is True
    assert await push_remote_action(redis, 7, "fit") is True
    assert await take_remote_actions(redis, 7) == ["pan_left", "fit"]
    assert not await take_remote_actions(redis, 7)
    assert redis.ttl[remote_key(7)] == 20
    assert REMOTE_DISPLAY["fit"] == "适应画面"


@pytest.mark.asyncio
async def test_queue_drops_the_oldest_past_the_cap() -> None:
    """A stuck editor does not accumulate an unbounded list."""
    redis = _FakeRedis()
    for _ in range(MAX_QUEUED + 2):
        await push_remote_action(redis, 3, "pan_up")
    assert len(await take_remote_actions(redis, 3)) == MAX_QUEUED


@pytest.mark.asyncio
async def test_bytes_from_redis_are_decoded() -> None:
    """A client without decode_responses still yields action names."""

    class _BytesRedis(_FakeRedis):
        """Returns the raw bytes a Redis client emits without decode_responses."""

        def stored(self, key: str) -> list[bytes]:
            """Encode stored actions the way Redis would."""
            return [item.encode("utf-8") for item in self.lists.get(key, [])]

    redis = _BytesRedis()
    await push_remote_action(redis, 1, "zoom_out")
    assert await take_remote_actions(redis, 1) == ["zoom_out"]
