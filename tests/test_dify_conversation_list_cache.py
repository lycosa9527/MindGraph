"""Tests for the Redis-backed MindMate conversation list cache."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Optional
from unittest.mock import MagicMock

import pytest

from services.dify.cached_conversation_list import list_cached_unified_conversations
from services.dify.unified_conversation_support import UnifiedConversation
from services.dify.unified_conversations import page_unified_conversations
from services.redis.cache import redis_dify_conversation_list_cache as cache_mod
from tests.typing_helpers import as_user


def _row(conv_id: str, updated_at: int, *, channel: str = "web") -> UnifiedConversation:
    """Build one catalog row."""
    return UnifiedConversation(
        id=conv_id,
        name=conv_id,
        created_at=updated_at - 10,
        updated_at=updated_at,
        channel=channel,
        dify_user="mg_user_7",
        server=1,
        mindbot_config_id=None,
    )


class _FakeRedis:
    """In-memory Redis stand-in for catalog get/set/delete."""

    def __init__(self) -> None:
        self.store: dict[str, Any] = {}

    async def get(self, key: str) -> Any:
        """Return a stored payload."""
        return self.store.get(key)

    async def set(
        self,
        key: str,
        value: Any,
        ex: Optional[int] = None,
        nx: bool = False,
    ) -> bool:
        """Store a payload; TTL is ignored in unit tests."""
        del ex
        if nx and key in self.store:
            return False
        self.store[key] = value
        return True

    async def delete(self, *keys: str) -> int:
        """Drop stored payloads."""
        removed = 0
        for key in keys:
            if self.store.pop(key, None) is not None:
                removed += 1
        return removed

    async def eval(self, _script: str, _numkeys: int, *args: Any) -> int:
        """Fill the catalog only when the generation token still matches."""
        list_key, generation_key, expected, payload, _ttl = args
        if self.store.get(generation_key) != expected:
            return 0
        self.store[list_key] = payload
        return 1


def test_page_unified_conversations_walks_last_id() -> None:
    """Cached catalogs page after the named conversation id."""
    rows = [_row("a", 30), _row("b", 20), _row("c", 10)]
    first, first_more = page_unified_conversations(rows, limit=1)
    second, second_more = page_unified_conversations(rows, limit=1, last_id="a")
    missing, missing_more = page_unified_conversations(rows, limit=1, last_id="gone")

    assert [row.id for row in first] == ["a"]
    assert first_more is True
    assert [row.id for row in second] == ["b"]
    assert second_more is True
    assert missing == []
    assert missing_more is False


@pytest.mark.asyncio
async def test_conversation_list_cache_round_trip(monkeypatch: pytest.MonkeyPatch) -> None:
    """A stored catalog comes back as unified rows and can be invalidated."""
    fake = _FakeRedis()
    monkeypatch.setattr(cache_mod, "is_redis_available", lambda: True)
    monkeypatch.setattr(cache_mod, "get_async_redis", lambda: fake)

    rows = [_row("bot-1", 300, channel="mindbot"), _row("web-1", 200)]
    await cache_mod.set_cached_conversation_list(7, rows)
    cached = await cache_mod.get_cached_conversation_list(7)
    await cache_mod.invalidate_conversation_list_cache(7)
    missing = await cache_mod.get_cached_conversation_list(7)

    assert cached is not None
    assert [row.id for row in cached] == ["bot-1", "web-1"]
    assert cached[0].channel == "mindbot"
    assert missing is None


@pytest.mark.asyncio
async def test_corrupt_conversation_list_cache_is_a_miss(monkeypatch: pytest.MonkeyPatch) -> None:
    """A damaged catalog payload is dropped instead of looking like empty history."""
    fake = _FakeRedis()
    monkeypatch.setattr(cache_mod, "is_redis_available", lambda: True)
    monkeypatch.setattr(cache_mod, "get_async_redis", lambda: fake)
    fake.store[cache_mod.conversation_list_cache_key(7)] = b'{"id":"broken"}'

    cached = await cache_mod.get_cached_conversation_list(7)

    assert cached is None
    assert cache_mod.conversation_list_cache_key(7) not in fake.store


@pytest.mark.asyncio
async def test_stale_catalog_fill_cannot_restore_invalidated_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A fill that started before invalidation must not write the old catalog back."""
    fake = _FakeRedis()
    monkeypatch.setattr(cache_mod, "is_redis_available", lambda: True)
    monkeypatch.setattr(cache_mod, "get_async_redis", lambda: fake)

    generation = await cache_mod.read_conversation_list_cache_generation(7)
    await cache_mod.set_cached_conversation_list(7, [_row("web-1", 200)], generation=generation)
    await cache_mod.invalidate_conversation_list_cache(7)
    await cache_mod.set_cached_conversation_list(7, [_row("web-1", 200)], generation=generation)

    assert generation is not None
    assert await cache_mod.get_cached_conversation_list(7) is None


@pytest.mark.asyncio
async def test_cached_list_hit_skips_dify(monkeypatch: pytest.MonkeyPatch) -> None:
    """A warm Redis catalog is paged without walking Dify."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")
    cached_rows = [_row("a", 30), _row("b", 20)]

    async def _hit(_user_id: int) -> list[UnifiedConversation]:
        return cached_rows

    async def _should_not_load(*_args: object, **_kwargs: object) -> list[UnifiedConversation]:
        raise AssertionError("Dify catalog load should not run on a cache hit")

    monkeypatch.setattr(
        "services.dify.cached_conversation_list.conversation_list_cache_enabled",
        lambda: True,
    )
    monkeypatch.setattr("services.dify.cached_conversation_list.is_redis_available", lambda: True)
    monkeypatch.setattr("services.dify.cached_conversation_list.get_cached_conversation_list", _hit)
    monkeypatch.setattr(
        "services.dify.cached_conversation_list.load_unified_conversation_catalog",
        _should_not_load,
    )

    rows, has_more = await list_cached_unified_conversations(MagicMock(), as_user(user), limit=1)

    assert [row.id for row in rows] == ["a"]
    assert has_more is True


@pytest.mark.asyncio
async def test_cached_list_miss_loads_and_stores_catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    """A cache miss walks Dify once, stores the catalog, and pages from it."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")
    catalog = [_row("a", 30), _row("b", 20), _row("c", 10)]
    stored: list[UnifiedConversation] = []
    loads = {"count": 0}

    async def _miss(_user_id: int) -> None:
        return None

    async def _load(_db: object, _user: object) -> list[UnifiedConversation]:
        loads["count"] += 1
        return catalog

    async def _store(
        _user_id: int,
        rows: list[UnifiedConversation],
        *,
        generation: Optional[str] = None,
    ) -> None:
        del generation
        stored.extend(rows)

    async def _no_stampede(
        _cache_key: str,
        loader: Any,
        cache_reader: Any = None,
        **_kwargs: object,
    ) -> list[UnifiedConversation]:
        del cache_reader
        return await loader()

    monkeypatch.setattr(
        "services.dify.cached_conversation_list.conversation_list_cache_enabled",
        lambda: True,
    )
    monkeypatch.setattr("services.dify.cached_conversation_list.is_redis_available", lambda: True)
    monkeypatch.setattr("services.dify.cached_conversation_list.get_cached_conversation_list", _miss)
    monkeypatch.setattr(
        "services.dify.cached_conversation_list.load_unified_conversation_catalog",
        _load,
    )

    async def _generation(_user_id: int) -> str:
        return "gen-1"

    monkeypatch.setattr(
        "services.dify.cached_conversation_list.read_conversation_list_cache_generation",
        _generation,
    )
    monkeypatch.setattr("services.dify.cached_conversation_list.set_cached_conversation_list", _store)
    monkeypatch.setattr("services.dify.cached_conversation_list.with_stampede_lock", _no_stampede)

    rows, has_more = await list_cached_unified_conversations(
        MagicMock(),
        as_user(user),
        limit=2,
        last_id="a",
    )

    assert loads["count"] == 1
    assert [row.id for row in stored] == ["a", "b", "c"]
    assert [row.id for row in rows] == ["b", "c"]
    assert has_more is False


@pytest.mark.asyncio
async def test_cached_list_falls_back_when_redis_is_down(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without Redis the original per-page Dify list path still runs."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")
    seen: dict[str, object] = {}

    async def _direct(_db: object, _user: object, *, limit: int, last_id: Optional[str]):
        seen["limit"] = limit
        seen["last_id"] = last_id
        return [_row("web-1", 200)], False

    monkeypatch.setattr("services.dify.cached_conversation_list.is_redis_available", lambda: False)
    monkeypatch.setattr(
        "services.dify.cached_conversation_list.list_unified_conversations",
        _direct,
    )

    rows, has_more = await list_cached_unified_conversations(
        MagicMock(),
        as_user(user),
        limit=20,
        last_id="prev",
    )

    assert seen == {"limit": 20, "last_id": "prev"}
    assert [row.id for row in rows] == ["web-1"]
    assert has_more is False
