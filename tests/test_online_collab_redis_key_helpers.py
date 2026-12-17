"""Workshop key formats and ownership-checked purge on disposable Redis."""

from __future__ import annotations

import pytest

from services.online_collab.redis.online_collab_redis_keys import (
    client_op_dedupe_key,
    code_to_diagram_key,
    idle_scores_key,
    live_spec_key,
    purge_online_collab_redis_keys,
    registry_org_key,
    resync_rate_limit_key,
    session_meta_key,
)
from tests.isolated_redis import isolated_redis


def test_resync_rate_limit_key_stable_shape(monkeypatch):
    """Test resync rate limit key stable shape."""
    monkeypatch.setenv("COLLAB_REDIS_HASH_TAGS", "0")
    key = resync_rate_limit_key("ABC", 42)
    assert "ABC" in key
    assert "42" in key


def test_client_op_dedupe_truncates_long_id(monkeypatch):
    """Test client op dedupe truncates long id."""
    monkeypatch.setenv("COLLAB_REDIS_HASH_TAGS", "0")
    long_id = "x" * 200
    key = client_op_dedupe_key("ROOM", 7, long_id)
    assert len(key) < len(long_id) + 80


@pytest.mark.asyncio
async def test_purge_cleans_global_indexes_only_for_current_binding(monkeypatch):
    """A delayed cleanup must not purge a reused room or its global indexes."""
    monkeypatch.setenv("COLLAB_REDIS_HASH_TAGS", "1")
    code = "ABC-123"
    async with isolated_redis() as redis:
        await redis.set(live_spec_key(code), "edits")
        await redis.execute_command("HSET", session_meta_key(code), "org_id", "88", "visibility", "organization")
        await redis.execute_command("ZADD", idle_scores_key(), 1, code)
        await redis.execute_command("SADD", registry_org_key(88), code)
        assert not await purge_online_collab_redis_keys(redis, code, "old")
        await redis.set(code_to_diagram_key(code), "new")
        assert not await purge_online_collab_redis_keys(redis, code, "old")
        assert await redis.get(live_spec_key(code)) == "edits"
        assert await redis.exists(idle_scores_key(), registry_org_key(88)) == 2
        assert await purge_online_collab_redis_keys(redis, code, "new")
        assert not await redis.exists(live_spec_key(code), idle_scores_key(), registry_org_key(88))
