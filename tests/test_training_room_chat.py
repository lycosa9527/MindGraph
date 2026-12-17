"""Hands, questions, and comments stay in the chat. Danmu only flies."""

import json
from typing import Any, Optional
from unittest.mock import patch

import pytest

from services.features.training.room_chat import (
    RoomRejected,
    clean_room_text,
    post_room_message,
    read_room,
    room_post_allowed,
)
from services.features.training.sse import frame_from_payload


class FakeRedis:
    """In-memory lists, hashes, and expiry for one room test."""

    def __init__(self) -> None:
        self.now = 0.0
        self.values: dict[str, str] = {}
        self.expiry: dict[str, float] = {}
        self.lists: dict[str, list[str]] = {}
        self.hashes: dict[str, dict[str, str]] = {}
        self.published: list[tuple[str, str]] = []

    def advance(self, seconds: float) -> None:
        """Move the clock so a rate-limit key can expire."""
        self.now += seconds

    def _drop_if_stale(self, key: str) -> None:
        expires = self.expiry.get(key)
        if expires is None or expires > self.now:
            return
        self.expiry.pop(key, None)
        self.values.pop(key, None)
        self.lists.pop(key, None)
        self.hashes.pop(key, None)

    async def get(self, key: str) -> Optional[str]:
        """Return a string value."""
        self._drop_if_stale(key)
        return self.values.get(key)

    async def set(self, key: str, value: str, ex: Optional[int] = None, nx: bool = False) -> bool:
        """Store a string. ``nx`` fails while the key is still alive."""
        self._drop_if_stale(key)
        if nx and key in self.values:
            return False
        self.values[key] = value
        if ex is not None:
            self.expiry[key] = self.now + ex
        return True

    async def incr(self, key: str) -> int:
        """Increase a counter, starting at 1."""
        self._drop_if_stale(key)
        current = int(self.values.get(key) or 0) + 1
        self.values[key] = str(current)
        return current

    async def expire(self, key: str, seconds: int) -> bool:
        """Remember a TTL. The test clock does not move unless ``advance`` is called."""
        self.expiry[key] = self.now + seconds
        return True

    async def rpush(self, key: str, value: str) -> int:
        """Append one chat line."""
        self._drop_if_stale(key)
        rows = self.lists.setdefault(key, [])
        rows.append(value)
        return len(rows)

    async def ltrim(self, key: str, start: int, end: int) -> bool:
        """Keep a slice, with Redis-style negative indexes."""
        rows = self.lists.get(key, [])
        count = len(rows)

        def norm(index: int) -> int:
            return index + count if index < 0 else index

        self.lists[key] = rows[norm(start) : norm(end) + 1]
        return True

    async def lrange(self, key: str, start: int, end: int) -> list[str]:
        """Read a slice of the chat log."""
        self._drop_if_stale(key)
        rows = self.lists.get(key, [])
        count = len(rows)

        def norm(index: int) -> int:
            return index + count if index < 0 else index

        stop = count if end == -1 else norm(end) + 1
        return rows[norm(start) : stop]

    async def hset(self, key: str, field: str, value: str) -> int:
        """Store one raised hand."""
        self._drop_if_stale(key)
        bucket = self.hashes.setdefault(key, {})
        bucket[field] = value
        return 1

    async def hget(self, key: str, field: str) -> Optional[str]:
        """Read one raised hand."""
        self._drop_if_stale(key)
        return self.hashes.get(key, {}).get(field)

    async def hdel(self, key: str, field: str) -> int:
        """Lower one hand."""
        self._drop_if_stale(key)
        bucket = self.hashes.get(key, {})
        existed = field in bucket
        bucket.pop(field, None)
        return int(existed)

    async def hgetall(self, key: str) -> dict[str, str]:
        """Every hand still up."""
        self._drop_if_stale(key)
        return dict(self.hashes.get(key, {}))

    async def publish(self, channel: str, message: str) -> int:
        """Record a pub/sub message."""
        self.published.append((channel, message))
        return 1


def _patch(redis: FakeRedis) -> Any:
    return (
        patch("services.features.training.room_chat.get_async_redis", return_value=redis),
        patch("services.features.training.sse.get_async_redis", return_value=redis),
    )


def test_room_permissions_keep_the_host_in_the_chat_only() -> None:
    """Followers can raise a hand. The host answers in the chat."""
    assert room_post_allowed(kind="hand", instructor=False, in_class=True) is None
    assert room_post_allowed(kind="danmu", instructor=False, in_class=True) is None
    assert room_post_allowed(kind="comment", instructor=True, in_class=False) is None
    assert room_post_allowed(kind="hand", instructor=True, in_class=True) == "instructor_watches"
    assert room_post_allowed(kind="question", instructor=False, in_class=False) == "class_only"


def test_clean_room_text_keeps_short_danmu_and_known_emoji() -> None:
    """Danmu is one short line. An unknown emoji is refused."""
    assert clean_room_text("danmu", "  你好\n同学  ") == "你好 同学"
    assert len(clean_room_text("danmu", "课" * 40)) == 30
    assert clean_room_text("emoji", "👍") == "👍"
    assert clean_room_text("hand", "ignored") == ""
    with pytest.raises(RoomRejected) as empty:
        clean_room_text("question", "   ")
    assert empty.value.code == "empty"
    with pytest.raises(RoomRejected) as emoji:
        clean_room_text("emoji", "👍👍")
    assert emoji.value.code == "bad_emoji"


@pytest.mark.asyncio
async def test_question_stays_in_chat_and_danmu_only_flies() -> None:
    """A question is still there for someone who joins late. A danmu is not."""
    redis = FakeRedis()
    patches = _patch(redis)
    with patches[0], patches[1]:
        question = await post_room_message(
            3,
            "sess",
            user_id=9,
            name="林晓",
            kind="question",
            text="这一步为什么先写根？",
        )
        danmu = await post_room_message(
            3,
            "sess",
            user_id=9,
            name="林晓",
            kind="danmu",
            text="听懂了",
        )
        room = await read_room(3, "sess")
    assert question is not None
    assert danmu is not None
    assert [row["kind"] for row in room["messages"]] == ["question"]
    assert room["messages"][0]["text"] == "这一步为什么先写根？"
    assert len(redis.published) == 2
    frame = frame_from_payload(redis.published[1][1])
    assert frame is not None
    assert frame.startswith("event: room\n")
    payload = json.loads(frame.split("data: ", 1)[1])
    assert payload["kind"] == "danmu"
    assert payload["text"] == "听懂了"


@pytest.mark.asyncio
async def test_raise_and_lower_a_hand_once() -> None:
    """A second raise does nothing. Lowering removes the name from the list."""
    redis = FakeRedis()
    patches = _patch(redis)
    with patches[0], patches[1]:
        first = await post_room_message(3, "sess", user_id=4, name="Ada", kind="hand", text="")
        again = await post_room_message(3, "sess", user_id=4, name="Ada", kind="hand", text="")
        room = await read_room(3, "sess")
        lowered = await post_room_message(3, "sess", user_id=4, name="Ada", kind="hand_down", text="")
        after = await read_room(3, "sess")
    assert first is not None and first["kind"] == "hand"
    assert again is None
    assert room["hands"] == [{"user_id": 4, "name": "Ada"}]
    assert lowered is not None and lowered["kind"] == "hand_down"
    assert after["hands"] == []
    assert [row["kind"] for row in after["messages"]] == ["hand", "hand_down"]


@pytest.mark.asyncio
async def test_danmu_waits_before_the_next_one() -> None:
    """Two danmu in a row from the same person are refused until the gap passes."""
    redis = FakeRedis()
    patches = _patch(redis)
    with patches[0], patches[1]:
        await post_room_message(3, "sess", user_id=4, name="Ada", kind="danmu", text="第一条")
        with pytest.raises(RoomRejected) as limited:
            await post_room_message(3, "sess", user_id=4, name="Ada", kind="danmu", text="第二条")
        redis.advance(2)
        second = await post_room_message(3, "sess", user_id=4, name="Ada", kind="danmu", text="第二条")
    assert limited.value.code == "rate_limited"
    assert second is not None
    assert second["text"] == "第二条"
