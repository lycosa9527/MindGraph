"""Offline PostgreSQL statement and session checks for the diagram cache."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.dialects import postgresql

from services.redis.cache._redis_diagram_cache_helpers import QUOTA_CHECK_ERROR
from services.redis.cache._redis_diagram_db import create_diagram_row, load_diagram_row
from services.redis.cache.redis_diagram_cache import RedisDiagramCache

_SQL = "services.redis.cache._redis_diagram_db"
_CACHE = "services.redis.cache.redis_diagram_cache"
_NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _metadata() -> dict[str, object]:
    return {
        "id": "diag-1",
        "user_id": 7,
        "title": "Title",
        "language": "zh",
        "diagram_type": "mind_map",
        "created_at": _NOW,
        "updated_at": _NOW,
        "is_deleted": False,
        "is_pinned": True,
        "folder_id": "folder-2",
        "library_saved_at": None,
        "knowledge_package_id": 91,
    }


def _session(*results: object) -> MagicMock:
    db = MagicMock()
    db.__aenter__.return_value = db
    db.execute = AsyncMock(side_effect=results)
    db.commit = AsyncMock()
    db.rollback = AsyncMock()
    return db


def _sql(db: MagicMock) -> list[str]:
    return [
        str(call.args[0].compile(dialect=postgresql.dialect(), compile_kwargs={"render_postcompile": True}))
        for call in db.execute.await_args_list
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("limited", [True, False])
async def test_create_quota_and_insert_share_session(limited: bool) -> None:
    """Capped creates lock before counting; unlimited creates skip both operations."""
    owner, count, inserted = MagicMock(), MagicMock(), MagicMock()
    owner.scalar_one_or_none.return_value = 7
    count.scalar_one.return_value = 19
    inserted.mappings.return_value.one.return_value = _metadata()
    db = _session(owner, count, inserted) if limited else _session(owner, inserted)
    with patch(f"{_SQL}.user_rls_session") as session:
        session.return_value = db
        data, error = await create_diagram_row(7, 20 if limited else 0, "New", "mind_map", {}, "zh", None, _NOW, 42)
    session.assert_called_once_with(7, 42)
    db.__aexit__.assert_awaited_once()
    assert data and data["title"] == "New" and error is None
    statements = _sql(db)
    assert ("FOR NO KEY UPDATE" in statements[0]) is limited
    if limited:
        assert len(statements) == 3
        assert "count(*)" in statements[1]
        assert "diagrams.is_deleted IS false" in statements[1]
    else:
        assert len(statements) == 2
    assert statements[-1].startswith("INSERT INTO diagrams")
    assert "RETURNING diagrams.id" in statements[-1]
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("failed", [True, False])
async def test_no_insert_if_quota_unreadable_or_full(failed: bool) -> None:
    """Blocked creates close the RLS session without attempting a commit."""
    count = MagicMock()
    count.scalar_one.return_value = 20
    db = _session(MagicMock(), ConnectionError("down") if failed else count)
    with patch(f"{_SQL}.user_rls_session") as session:
        session.return_value = db
        row, error = await create_diagram_row(7, 20, "Title", "mind_map", {}, "zh", None, _NOW)
    assert row is None
    assert error == (QUOTA_CHECK_ERROR if failed else "diagram_limit_reached:20")
    assert len(_sql(db)) == 2
    db.commit.assert_not_awaited()
    db.__aexit__.assert_awaited_once()


@pytest.mark.asyncio
async def test_read_projection_normalizes_legacy_spec() -> None:
    """Detail reads select one active projection and don't fetch relationships."""
    result = MagicMock()
    result.mappings.return_value.one_or_none.return_value = {
        **_metadata(),
        "spec": '{"topic":"legacy"}',
        "thumbnail": None,
    }
    db = _session(result)
    with patch(f"{_SQL}.user_rls_session") as session:
        session.return_value = db
        data = await load_diagram_row(7, "diag-1")
    assert data and data["spec"] == {"topic": "legacy"}
    assert data["updated_at"] == _NOW.isoformat()
    (select_sql,) = _sql(db)
    assert "diagrams.is_deleted IS false" in select_sql
    assert "diagrams.workshop_code" not in select_sql
    assert "diagrams.dify_user_key" not in select_sql


@pytest.mark.asyncio
@pytest.mark.parametrize("meta_only", [True, False])
async def test_update_stops_at_deleted_row(meta_only: bool) -> None:
    """Even with a stale cached row, a soft-deleted diagram cannot be modified."""
    cache = RedisDiagramCache()
    result = MagicMock(rowcount=0)
    result.mappings.return_value.one_or_none.return_value = None
    db = _session(result)
    with (
        patch(f"{_SQL}.user_rls_session") as session,
        patch.object(cache, "get_diagram", side_effect=AssertionError("unexpected pre-read")),
        patch.object(cache, "_redis_client", return_value=None),
        patch.object(cache, "invalidate_diagram") as invalidate,
    ):
        session.return_value = db
        if meta_only:
            ok, error = await cache.update_diagram_meta_only(7, "diag-1", "T", None)
        else:
            ok, _, error = await cache.save_diagram(7, "diag-1", "T", "mind_map", {})
    assert not ok and error == "Diagram not found"
    (statement,) = _sql(db)
    assert "diagrams.is_deleted IS false" in statement
    assert ("spec=" in statement) is not meta_only
    db.commit.assert_not_awaited()
    invalidate.assert_not_awaited()


@pytest.mark.asyncio
async def test_write_through_uses_persisted_metadata_after_session_exit() -> None:
    """The committed pin, folder, type and language win over caller assumptions."""
    cache = RedisDiagramCache()
    result = MagicMock()
    result.mappings.return_value.one_or_none.return_value = _metadata()
    db = _session(result)
    with (
        patch(f"{_SQL}.user_rls_session") as session,
        patch.object(cache, "_redis_client", return_value=MagicMock()),
        patch(f"{_CACHE}.cache_generation", return_value="token"),
        patch(f"{_CACHE}.fill_detail_cache") as fill,
    ):
        session.return_value = db

        async def check_commit(*_args: object, **_kwargs: object) -> None:
            db.commit.assert_awaited_once()
            db.__aexit__.assert_awaited_once()

        fill.side_effect = check_commit
        ok, _, error = await cache.save_diagram(7, "diag-1", "T", "other", {"topic": "x"}, language="en")
    assert ok and error is None
    fill.assert_awaited_once()
    call = fill.await_args
    assert call is not None
    payload = call.args[3]
    assert payload["language"] == "zh" and payload["diagram_type"] == "mind_map"
    assert payload["folder_id"] == "folder-2" and payload["is_pinned"]
    assert payload["knowledge_package_id"] == 91 and payload["spec"] == {"topic": "x"}
    assert "diagrams.spec" not in _sql(db)[0].split("RETURNING")[1]


@pytest.mark.asyncio
async def test_failed_commit_does_not_publish() -> None:
    """Redis must not receive an uncommitted row or invalidate the last good copy."""
    cache = RedisDiagramCache()
    result = MagicMock()
    result.mappings.return_value.one_or_none.return_value = _metadata()
    db = _session(result)
    db.commit.side_effect = ConnectionError("down")
    with (
        patch(f"{_SQL}.user_rls_session") as session,
        patch.object(cache, "_redis_client", return_value=MagicMock()),
        patch(f"{_CACHE}.cache_generation", return_value="token"),
        patch(f"{_CACHE}.fill_detail_cache") as fill,
        patch(f"{_CACHE}.invalidate_cache") as invalidate,
    ):
        session.return_value = db
        ok, _, error = await cache.save_diagram(7, "diag-1", "T", "mind_map", {})
    assert not ok and error
    db.rollback.assert_awaited_once()
    fill.assert_not_awaited()
    invalidate.assert_not_awaited()


@pytest.mark.asyncio
async def test_repeated_soft_delete_repairs_cache() -> None:
    """Retrying a successful delete must retry the cache invalidation too."""
    db = _session(MagicMock(rowcount=0), MagicMock())
    cache = RedisDiagramCache()
    with patch(f"{_CACHE}.user_rls_session") as session, patch.object(cache, "invalidate_diagram") as invalidate:
        session.return_value = db
        assert await cache.delete_diagram(7, "diag-1") == (True, None)
    assert _sql(db)[1].startswith("SELECT diagrams.id ")
    invalidate.assert_awaited_once_with(7, "diag-1")


@pytest.mark.asyncio
async def test_folder_delete_locks_before_collecting_cache_keys() -> None:
    """Block folder assignments and collect just the IDs before the FK clears them."""
    filed = MagicMock()
    filed.scalars.return_value.all.return_value = ["diag-1", "diag-2"]
    db = _session(MagicMock(), filed, MagicMock())
    cache = RedisDiagramCache()
    with patch(f"{_CACHE}.user_rls_session") as session, patch.object(cache, "invalidate_diagrams") as invalidate:
        session.return_value = db
        assert await cache.delete_diagram_folder(7, "folder-2") == (True, None)
    lock, ids, delete = _sql(db)
    assert "FOR UPDATE" in lock
    assert ids.startswith("SELECT diagrams.id ")
    assert delete.startswith("DELETE FROM diagram_folders")
    db.commit.assert_awaited_once()
    invalidate.assert_awaited_once_with(7, ["diag-1", "diag-2"])
