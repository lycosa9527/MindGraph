"""Tests for diagram cache durability (Layer D): invalidate + soft CAS helpers."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import orjson
import pytest

from routers.api.diagrams import _as_utc_aware_datetime, _updated_at_matches
from services.redis.cache._redis_diagram_cache_helpers import DIAGRAM_KEY, USER_LIST_KEY
from services.redis.cache._redis_diagram_list import USER_LIST_GEN_KEY
from services.redis.cache.redis_diagram_cache import RedisDiagramCache


def test_as_utc_aware_datetime_accepts_z_suffix() -> None:
    """Z and +00:00 normalize to the same UTC instant."""
    with_z = _as_utc_aware_datetime("2026-01-01T12:00:00Z")
    with_offset = _as_utc_aware_datetime("2026-01-01T12:00:00+00:00")
    assert with_z == with_offset
    assert with_z.tzinfo is not None


def test_updated_at_matches_tolerant_of_z_vs_offset() -> None:
    """CAS compare treats Z and +00:00 as equal."""
    expected = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    assert _updated_at_matches(expected, "2026-01-01T12:00:00Z") is True
    assert _updated_at_matches(expected, "2026-01-01T12:00:00+00:00") is True
    assert _updated_at_matches(expected, "2026-01-01T12:00:01Z") is False
    assert _updated_at_matches(expected, None) is False


def test_updated_at_matches_naive_stored_as_utc() -> None:
    """Naive stored timestamps are treated as UTC."""
    expected = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    assert _updated_at_matches(expected, "2026-01-01T12:00:00") is True


class _FakeRedis:
    """Strings, pipelines and the list fill script, enough for the list cache."""

    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        """GET."""
        return self.data.get(key)

    async def set(self, key: str, value: object, **_kwargs: object) -> bool:
        """SET; options are ignored."""
        self.data[key] = value.decode() if isinstance(value, bytes) else str(value)
        return True

    async def delete(self, *keys: str) -> int:
        """DEL."""
        return sum(1 for key in keys if self.data.pop(key, None) is not None)

    async def exists(self, key: str) -> int:
        """EXISTS."""
        return int(key in self.data)

    def pipeline(self, transaction: bool = True) -> "_FakePipeline":
        """Pipeline that runs its queued commands on execute."""
        del transaction
        return _FakePipeline(self)

    def register_script(self, _source: str) -> "_FakeFillScript":
        """The list fill script, whatever the source."""
        return _FakeFillScript(self)


class _FakePipeline:
    def __init__(self, redis: _FakeRedis) -> None:
        self._redis = redis
        self._ops: list[tuple[str, tuple[object, ...], dict[str, object]]] = []

    async def __aenter__(self) -> "_FakePipeline":
        return self

    async def __aexit__(self, *_exc: object) -> None:
        return None

    def delete(self, *keys: str) -> "_FakePipeline":
        """Queue DEL."""
        self._ops.append(("delete", keys, {}))
        return self

    def set(self, key: str, value: object, **kwargs: object) -> "_FakePipeline":
        """Queue SET."""
        self._ops.append(("set", (key, value), kwargs))
        return self

    async def execute(self) -> list[object]:
        """Run the queued commands in order."""
        return [await getattr(self._redis, name)(*args, **kwargs) for name, args, kwargs in self._ops]


class _FakeFillScript:
    """Python twin of the list fill Lua: SET NX only while the generation is unchanged."""

    def __init__(self, redis: _FakeRedis) -> None:
        self._redis = redis

    async def __call__(self, keys: list[str], args: list[object]) -> int:
        list_key, gen_key = keys
        generation, payload, _ttl = args
        if self._redis.data.get(gen_key, "") != generation or list_key in self._redis.data:
            return 0
        await self._redis.set(list_key, payload)
        return 1


_CACHE_MODULE = "services.redis.cache.redis_diagram_cache"


@pytest.mark.asyncio
async def test_invalidate_diagram_deletes_diagram_and_list_keys() -> None:
    """invalidate_diagram removes the diagram and list keys and replaces the generation."""
    cache = RedisDiagramCache()
    redis = _FakeRedis()
    diagram_key = DIAGRAM_KEY.format(user_id=7, diagram_id="diag-1")
    redis.data[diagram_key] = "{}"
    redis.data[USER_LIST_KEY.format(user_id=7)] = "{}"
    redis.data[USER_LIST_GEN_KEY.format(user_id=7)] = "before"

    with (
        patch.object(cache, "_use_redis", return_value=True),
        patch(f"{_CACHE_MODULE}.get_async_redis", return_value=redis),
    ):
        await cache.invalidate_diagram(7, "diag-1")

    assert diagram_key not in redis.data
    assert USER_LIST_KEY.format(user_id=7) not in redis.data
    assert redis.data[USER_LIST_GEN_KEY.format(user_id=7)] != "before"


@pytest.mark.asyncio
async def test_list_fill_skipped_when_invalidated_during_load() -> None:
    """A reader that loaded before a save must not cache its older list."""
    cache = RedisDiagramCache()
    redis = _FakeRedis()
    stale_rows = [_list_row("old", "before save", "mindgraph", "2026-01-01T00:00:00")]

    async def load_then_concurrent_save(_user_id: int, source_channel: str | None = None) -> list[dict[str, object]]:
        del source_channel
        await cache.invalidate_user_list(7)
        return list(stale_rows)

    with (
        patch.object(cache, "_use_redis", return_value=True),
        patch.object(cache, "_resolve_diagram_cap", new=AsyncMock(return_value=100)),
        patch(f"{_CACHE_MODULE}.load_diagram_list", new=load_then_concurrent_save),
        patch(f"{_CACHE_MODULE}.get_async_redis", return_value=redis),
    ):
        result = await cache.list_diagrams(7, page=1, page_size=10)

    assert result["total"] == 1
    assert USER_LIST_KEY.format(user_id=7) not in redis.data


@pytest.mark.asyncio
async def test_preload_fills_list_once() -> None:
    """Login preload caches the list, and a second preload does not reload it."""
    cache = RedisDiagramCache()
    redis = _FakeRedis()
    load_db = AsyncMock(return_value=[_list_row("m1", "circle", "mindgraph", "2026-01-01T00:00:00")])

    with (
        patch.object(cache, "_use_redis", return_value=True),
        patch(f"{_CACHE_MODULE}.load_diagram_list", new=load_db),
        patch(f"{_CACHE_MODULE}.get_async_redis", return_value=redis),
    ):
        assert await cache.preload_user_diagrams(7) is True
        assert await cache.preload_user_diagrams(7) is True

    load_db.assert_awaited_once_with(7)
    assert orjson.loads(redis.data[USER_LIST_KEY.format(user_id=7)])["total"] == 1


@pytest.mark.asyncio
async def test_save_diagram_deletes_key_when_redis_write_fails() -> None:
    """After DB success, Redis write failure must delete the diagram key."""
    cache = RedisDiagramCache()
    redis = MagicMock()
    redis.pipeline = MagicMock(side_effect=ConnectionError("redis down"))
    redis.delete = AsyncMock(return_value=1)

    with (
        patch.object(cache, "_use_redis", return_value=True),
        patch(f"{_CACHE_MODULE}.get_async_redis", return_value=redis),
        patch.object(cache, "_resolve_diagram_cap", new=AsyncMock(return_value=100)),
        patch.object(
            cache,
            "get_diagram",
            new=AsyncMock(
                return_value={
                    "id": "diag-1",
                    "created_at": "2026-01-01T00:00:00+00:00",
                    "is_pinned": False,
                    "folder_id": None,
                }
            ),
        ),
        patch(f"{_CACHE_MODULE}.update_diagram_row", new=AsyncMock(return_value=(True, None))),
    ):
        ok, diagram_id, error = await cache.save_diagram(
            user_id=7,
            diagram_id="diag-1",
            title="T",
            diagram_type="mind_map",
            spec={"topic": "x"},
        )

    assert ok is True
    assert diagram_id == "diag-1"
    assert error is None
    redis.delete.assert_awaited_once_with(DIAGRAM_KEY.format(user_id=7, diagram_id="diag-1"))


def _list_row(
    diagram_id: str,
    title: str,
    source_channel: str | None,
    updated_at: str,
) -> dict[str, object]:
    return {
        "id": diagram_id,
        "title": title,
        "source_channel": source_channel,
        "is_pinned": False,
        "updated_at": updated_at,
    }


@pytest.mark.asyncio
async def test_list_diagrams_rebuilds_cache_missing_source_channel_field() -> None:
    """Missing source_channel on a cached row is a miss for the unfiltered list."""
    cache = RedisDiagramCache()
    stale = [{"id": "old", "title": "circle"}]
    fresh = [
        _list_row("m1", "circle", "mindgraph", "2026-01-01T00:00:00"),
        _list_row("v1", "voice recording_202608230012", "voice_notes", "2026-01-02T00:00:00"),
        _list_row("v2", "Renamed", "voice_notes", "2026-01-03T00:00:00"),
    ]
    redis = _FakeRedis()
    redis.data[USER_LIST_KEY.format(user_id=7)] = json.dumps({"items": stale, "total": 1})

    with (
        patch.object(cache, "_use_redis", return_value=True),
        patch.object(cache, "_resolve_diagram_cap", new=AsyncMock(return_value=100)),
        patch(f"{_CACHE_MODULE}.load_diagram_list", new=AsyncMock(return_value=list(fresh))),
        patch(f"{_CACHE_MODULE}.get_async_redis", return_value=redis),
    ):
        result = await cache.list_diagrams(7, page=1, page_size=10)

    assert result["total"] == 3
    written = orjson.loads(redis.data[USER_LIST_KEY.format(user_id=7)])
    assert written["total"] == 3
    assert [row["id"] for row in written["items"]] == ["m1", "v1", "v2"]


@pytest.mark.asyncio
async def test_list_diagrams_channel_filter_reads_database_not_list_cache() -> None:
    """Provenance filter loads tagged rows from DB and does not rewrite the list cache."""
    cache = RedisDiagramCache()
    tagged = [
        _list_row("v2", "Renamed", "voice_notes", "2026-01-03T00:00:00"),
        _list_row("v1", "voice recording_202608230012", "voice_notes", "2026-01-02T00:00:00"),
    ]
    redis = MagicMock()
    redis.get = AsyncMock()
    redis.set = AsyncMock()
    load_db = AsyncMock(return_value=list(tagged))

    with (
        patch.object(cache, "_use_redis", return_value=True),
        patch.object(cache, "_resolve_diagram_cap", new=AsyncMock(return_value=100)),
        patch(f"{_CACHE_MODULE}.load_diagram_list", new=load_db),
        patch(f"{_CACHE_MODULE}.get_async_redis", return_value=redis),
    ):
        result = await cache.list_diagrams(
            7,
            page=1,
            page_size=1,
            source_channel="voice_notes",
        )

    load_db.assert_awaited_once_with(7, source_channel="voice_notes")
    assert result["total"] == 2
    assert result["has_more"] is True
    assert result["diagrams"][0]["id"] == "v2"
    redis.get.assert_not_called()
    redis.set.assert_not_called()
