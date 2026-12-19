"""Tests for diagram cache durability (Layer D): invalidate + soft CAS helpers."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import orjson
import pytest

from routers.api.diagrams import _as_utc_aware_datetime, _updated_at_matches
from services.redis.cache._redis_diagram_cache_helpers import CACHE_TTL, DIAGRAM_KEY, USER_LIST_KEY
from services.redis.cache._redis_diagram_list import USER_LIST_GEN_KEY
from services.redis.cache.redis_diagram_cache import DiagramLibraryUnavailable, RedisDiagramCache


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
    """Offline Redis strings, JSON documents, transactions and generation checks."""

    def __init__(self) -> None:
        self.data: dict[str, str] = {}
        self.ttls: dict[str, object] = {}

    def json(self) -> MagicMock:
        """Read a JSON root as a list, like RedisJSON with a JSONPath."""

        async def get(key: str, path: str) -> list[object] | None:
            assert path == "$"
            return [orjson.loads(self.data[key])] if key in self.data else None

        return MagicMock(get=get)

    async def get(self, key: str) -> str | None:
        """GET."""
        return self.data.get(key)

    async def set(self, key: str, value: object, **kwargs: object) -> bool:
        """SET, including the conditional initial generation."""
        if kwargs.get("nx") and key in self.data:
            return False
        self.data[key] = value.decode() if isinstance(value, bytes) else str(value)
        self.ttls[key] = kwargs.get("ex")
        return True

    async def delete(self, *keys: str) -> int:
        """DEL."""
        return sum(1 for key in keys if self.data.pop(key, None) is not None)

    async def exists(self, key: str) -> int:
        """EXISTS."""
        return int(key in self.data)

    def pipeline(self, transaction: bool = True) -> "_FakePipeline":
        """Pipeline that runs its queued commands on execute."""
        assert transaction
        return _FakePipeline(self)

    def register_script(self, source: str) -> "_FakeFillScript":
        """Return the matching Python implementation for either Lua script."""
        return _FakeFillScript(self, source)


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
    """Python twin of the Lua scripts: fenced fills and post-commit invalidation."""

    def __init__(self, redis: _FakeRedis, source: str) -> None:
        self._redis = redis
        self._source = source

    async def __call__(self, keys: list[str], args: list[object]) -> int:
        key, gen_key, *invalidated = keys
        generation, payload, ttl, *new_generation = args
        assert ("JSON.SET" in self._source) == key.startswith("diagram:")
        current = self._redis.data.get(gen_key)
        if invalidated:
            await self._redis.delete(key, *invalidated)
            await self._redis.set(gen_key, new_generation[0], ex=new_generation[1])
        if current != generation or key in self._redis.data:
            return 0
        await self._redis.set(key, payload, ex=ttl)
        return 1


_CACHE_MODULE = "services.redis.cache.redis_diagram_cache"
_DETAIL = DIAGRAM_KEY.format(user_id=7, diagram_id="diag-1")
_LIST = USER_LIST_KEY.format(user_id=7)
_GENERATION = USER_LIST_GEN_KEY.format(user_id=7)


@pytest.fixture(autouse=True)
def offline_stampede(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the shared stampede helper away from any configured Redis."""
    monkeypatch.setenv("CACHE_STAMPEDE_LOCK", "false")


def _diagram(title: str = "before") -> dict[str, object]:
    return {"id": "diag-1", "user_id": 7, "title": title, "diagram_type": "mind_map", "spec": {"topic": "x"}}


@pytest.mark.asyncio
async def test_invalidate_diagram_deletes_diagram_and_list_keys() -> None:
    """invalidate_diagram removes the diagram and list keys and replaces the generation."""
    cache = RedisDiagramCache()
    redis = _FakeRedis()
    diagram_key = DIAGRAM_KEY.format(user_id=7, diagram_id="diag-1")
    redis.data[diagram_key] = "{}"
    redis.data[USER_LIST_KEY.format(user_id=7)] = "{}"
    redis.data[USER_LIST_GEN_KEY.format(user_id=7)] = "before"

    with patch.object(cache, "_redis_client", return_value=redis):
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

    async def load_then_concurrent_save(
        _user_id: int, source_channel: str | None = None
    ) -> tuple[list[dict[str, object]], bool]:
        del source_channel
        await cache.invalidate_user_list(7)
        return list(stale_rows), True

    with (
        patch.object(cache, "_redis_client", return_value=redis),
        patch.object(cache, "_resolve_diagram_cap", new=AsyncMock(return_value=100)),
        patch(f"{_CACHE_MODULE}.load_diagram_list_result", new=load_then_concurrent_save),
    ):
        result = await cache.list_diagrams(7, page=1, page_size=10)

    assert result["total"] == 1
    assert USER_LIST_KEY.format(user_id=7) not in redis.data


@pytest.mark.asyncio
async def test_preload_fills_list_once() -> None:
    """Login preload caches the list, and a second preload does not reload it."""
    cache = RedisDiagramCache()
    redis = _FakeRedis()
    load_db = AsyncMock(return_value=([_list_row("m1", "circle", "mindgraph", "2026-01-01T00:00:00")], True))

    with (
        patch.object(cache, "_redis_client", return_value=redis),
        patch(f"{_CACHE_MODULE}.load_diagram_list_result", new=load_db),
    ):
        assert await cache.preload_user_diagrams(7) is True
        assert await cache.preload_user_diagrams(7) is True

    load_db.assert_awaited_once_with(7)
    assert orjson.loads(redis.data[USER_LIST_KEY.format(user_id=7)])["total"] == 1


@pytest.mark.asyncio
async def test_save_diagram_deletes_key_when_redis_write_fails() -> None:
    """After DB success, Redis write failure must still invalidate detail and list."""
    cache = RedisDiagramCache()
    redis = _FakeRedis()
    redis.data.update({_DETAIL: "old", _LIST: "old list", _GENERATION: "old token"})

    with (
        patch.object(cache, "_redis_client", return_value=redis),
        patch.object(redis, "register_script", side_effect=ConnectionError("redis down")),
        patch(f"{_CACHE_MODULE}.update_diagram_row", new=AsyncMock(return_value=(_diagram("T"), None))),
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
    assert _DETAIL not in redis.data
    assert _LIST not in redis.data
    assert redis.data[_GENERATION] != "old token"


@pytest.mark.asyncio
async def test_invalidation_retries_without_allocating_token() -> None:
    """Even if the transaction fails, remove all keys including the stale generation."""
    cache = RedisDiagramCache()
    redis = _FakeRedis()
    redis.data.update({_DETAIL: "old", _LIST: "old list", _GENERATION: "old token"})
    with (
        patch.object(cache, "_redis_client", return_value=redis),
        patch.object(redis, "pipeline", side_effect=ConnectionError("transaction failed")),
    ):
        await cache.invalidate_diagram(7, "diag-1")
    assert not redis.data


@pytest.mark.asyncio
async def test_library_waiter_reuses_winning_empty_list(monkeypatch: pytest.MonkeyPatch) -> None:
    """A concurrent preload can satisfy a cold paginated read, even for [] results."""
    cache = RedisDiagramCache()
    redis = _FakeRedis()
    lock_client = MagicMock()

    async def lose_lock(key: str, _value: str, **_kwargs: object) -> bool:
        assert key == f"cache:loading:{_LIST}"
        redis.data[_LIST] = '{"items":[],"total":0}'
        return False

    lock_client.set = lose_lock
    lock_client.exists = AsyncMock(return_value=0)
    monkeypatch.setenv("CACHE_STAMPEDE_LOCK", "true")
    with (
        patch.object(cache, "_redis_client", return_value=redis),
        patch("services.redis.cache.redis_cache_stampede.is_redis_available", return_value=True),
        patch("services.redis.cache.redis_cache_stampede.get_async_redis", return_value=lock_client),
        patch(f"{_CACHE_MODULE}.load_diagram_list_result") as load,
    ):
        assert (await cache.list_diagrams(7, max_per_user=20))["total"] == 0
    lock_client.exists.assert_awaited_once()
    load.assert_not_awaited()


def _list_row(
    diagram_id: str,
    title: str,
    source_channel: str | None,
    updated_at: str,
) -> dict[str, object]:
    return {
        "id": diagram_id,
        "title": title,
        "diagram_type": "mind_map",
        "share_role": "owner",
        "source_channel": source_channel,
        "is_learning_sheet": False,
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
        patch.object(cache, "_redis_client", return_value=redis),
        patch.object(cache, "_resolve_diagram_cap", new=AsyncMock(return_value=100)),
        patch(f"{_CACHE_MODULE}.load_diagram_list_result", new=AsyncMock(return_value=(list(fresh), True))),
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
        patch.object(cache, "_redis_client", return_value=redis),
        patch.object(cache, "_resolve_diagram_cap", new=AsyncMock(return_value=100)),
        patch(f"{_CACHE_MODULE}.load_diagram_list", new=load_db),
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


@pytest.mark.asyncio
@pytest.mark.parametrize("evict_token", [False, True])
async def test_detail_fill_cannot_undo_invalidation(evict_token: bool) -> None:
    """A slow SELECT cannot put a deleted/moved diagram back, even after token eviction."""
    cache = RedisDiagramCache()
    redis = _FakeRedis()

    async def stale_row(user_id: int, diagram_id: str) -> dict[str, object]:
        await cache.invalidate_diagram(user_id, diagram_id)
        if evict_token:
            await redis.delete(_GENERATION)
        return _diagram()

    with (
        patch.object(cache, "_redis_client", return_value=redis),
        patch(f"{_CACHE_MODULE}.load_diagram_row", new=stale_row),
    ):
        assert await cache.get_diagram(7, "diag-1") == _diagram()
    assert _DETAIL not in redis.data


@pytest.mark.asyncio
async def test_write_through_cannot_undo_newer_commit() -> None:
    """The late writer cannot overwrite a later save, even when its Redis work runs last."""
    cache = RedisDiagramCache()
    redis = _FakeRedis()
    redis.data[_LIST] = "old list"

    async def late_commit(*_args: object) -> tuple[dict[str, object], None]:
        with patch(f"{_CACHE_MODULE}.update_diagram_row", return_value=(_diagram("newer"), None)):
            assert await cache.save_diagram(7, "diag-1", "newer", "mind_map", {}) == (True, "diag-1", None)
        assert orjson.loads(redis.data[_DETAIL]) == _diagram("newer")
        assert redis.ttls[_DETAIL] == CACHE_TTL
        assert _LIST not in redis.data
        return _diagram("older"), None

    with (
        patch.object(cache, "_redis_client", return_value=redis),
        patch(f"{_CACHE_MODULE}.update_diagram_row", new=late_commit),
    ):
        assert await cache.save_diagram(7, "diag-1", "older", "mind_map", {}) == (True, "diag-1", None)
    assert _DETAIL not in redis.data


@pytest.mark.asyncio
async def test_malformed_detail_reloads_once_and_expires() -> None:
    """Reject a malformed cache entry and fill from PostgreSQL with a bounded TTL."""
    redis = _FakeRedis()
    cache = RedisDiagramCache()
    redis.data[_DETAIL] = json.dumps({**_diagram(), "user_id": 8})
    with (
        patch.object(cache, "_redis_client", return_value=redis),
        patch(f"{_CACHE_MODULE}.load_diagram_row", return_value=_diagram()) as load,
    ):
        assert await cache.get_diagram(7, "diag-1") == _diagram()
        assert await cache.get_diagram(7, "diag-1") == _diagram()
    load.assert_awaited_once_with(7, "diag-1")
    assert redis.ttls[_DETAIL] == CACHE_TTL


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_list", ["[]", "{}", "invalid", '{"items":null}', '{"items":[{}]}'])
async def test_malformed_list_then_failed_query_not_cached(bad_list: str) -> None:
    """A genuine empty library may be cached, but never a failed list or preload."""
    redis = _FakeRedis()
    cache = RedisDiagramCache()
    redis.data[_LIST] = bad_list
    with (
        patch.object(cache, "_redis_client", return_value=redis),
        patch("services.redis.cache._redis_diagram_list.user_rls_session", side_effect=ConnectionError("db down")),
    ):
        with pytest.raises(DiagramLibraryUnavailable):
            await cache.list_diagrams(7, max_per_user=20)
        assert _LIST not in redis.data
        assert not await cache.preload_user_diagrams(7)
        assert _LIST not in redis.data
    with (
        patch.object(cache, "_redis_client", return_value=redis),
        patch(f"{_CACHE_MODULE}.load_diagram_list_result", return_value=([], True)) as load,
    ):
        assert (await cache.list_diagrams(7, max_per_user=20))["total"] == 0
        assert (await cache.list_diagrams(7, max_per_user=20))["total"] == 0
    load.assert_awaited_once_with(7)
    assert orjson.loads(redis.data[_LIST])["items"] == []
