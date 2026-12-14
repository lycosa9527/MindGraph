"""Exercise conditional cache warming, secondary indexes and outage handling."""

from contextlib import nullcontext
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.exc import SQLAlchemyError

from models.domain.auth import Organization, User
from routers.auth.admin import organizations
from services.redis import keys, redis_async_ops
from services.redis.cache import redis_cache_loader as loader
from services.redis.cache import redis_org_cache, redis_user_cache
from tests.isolated_redis import isolated_redis
from utils.auth.school_tier import member_limit_for_org


@pytest.mark.asyncio
@pytest.mark.integration
async def test_warmup_preserves_newer_hash_and_checks_indexes(monkeypatch: pytest.MonkeyPatch) -> None:
    """An old PG page may arrive after a newer write or a changed invitation."""
    async with isolated_redis() as client:
        for module in (loader, redis_user_cache, redis_org_cache, redis_async_ops):
            monkeypatch.setattr(module, "get_async_redis", lambda: client)
        for module in (loader, redis_user_cache, redis_org_cache):
            monkeypatch.setattr(module, "is_redis_available", lambda: True)
        users = redis_user_cache.get_user_cache()
        orgs = redis_org_cache.get_org_cache()
        before = User(id=14, phone="1001", email="before@example.org", name="Before")
        after = User(id=14, phone="1002", email="after@example.org", name="After")
        org = Organization(id=2, code="NEW", invitation_code="NEW-2", name="New org")
        previous = Organization(id=2, code="OLD", invitation_code="OLD-2", name="Old org")
        assert await users.cache_user(after)
        assert await orgs.cache_org(org)
        assert not await users.cache_user_if_absent(before)
        with patch.object(loader, "system_rls_session") as session:
            db = MagicMock()
            session.return_value = nullcontext(db)
            user_page, org_page = MagicMock(), MagicMock()
            user_page.scalars.return_value = [before, User(id=15, phone="1003")]
            org_page.scalars.return_value = [previous]
            db.execute = AsyncMock(side_effect=[user_page, org_page])
            assert await loader.reload_cache_from_database()
        assert not await client.exists(keys.CACHE_LOADER_LOCK, "user:phone:1001", "org:invite:OLD-2")
        assert await client.hget("user:14", "name") == "After"
        assert await client.get("user:phone:1003") == "15"
        assert await client.ttl("user:15") > 0
        assert await client.ttl("user:phone:1003") > 0
        assert await client.hget("org:2", "name") == "New org"

        # Simulate legacy pointers left behind after a reassignment.
        await client.mset(
            {
                "user:phone:1001": "14",
                "user:email:before@example.org": "14",
                "org:code:OLD": "2",
                "org:invite:OLD-2": "2",
            }
        )
        with (
            patch.object(users, "_load_from_database", new=AsyncMock(return_value=None)) as load_user,
            patch.object(orgs, "_load_from_database", new=AsyncMock(return_value=None)) as load_org,
        ):
            assert await users.get_by_phone("1001") is None
            load_user.assert_awaited_once_with(phone="1001")
            assert await users.get_by_email("before@example.org") is None
            load_user.assert_awaited_with(email="before@example.org")
            assert await orgs.get_by_code("OLD") is None
            load_org.assert_awaited_once_with(code="OLD")
            assert await orgs.get_by_invitation_code("OLD-2") is None
            load_org.assert_awaited_with(invite_code="OLD-2")
            assert await users.get_by_phone("1002") is not None
            assert await orgs.get_by_invitation_code("NEW-2") is not None
        assert not await client.exists("user:phone:1001", "org:invite:OLD-2")


@pytest.mark.asyncio
@pytest.mark.integration
async def test_committed_deletion_fences_late_publishers(monkeypatch: pytest.MonkeyPatch) -> None:
    """A preload page and an earlier committed update can both arrive after DELETE."""
    async with isolated_redis() as client:
        for module in (redis_user_cache, redis_org_cache):
            monkeypatch.setattr(module, "get_async_redis", lambda: client)
            monkeypatch.setattr(module, "is_redis_available", lambda: True)
        users = redis_user_cache.get_user_cache()
        orgs = redis_org_cache.get_org_cache()
        user = User(id=14, phone="1001", email="shared@example.org")
        org = Organization(id=2, code="OLD", invitation_code="NEW-2", name="Before")
        assert await users.cache_user(user)
        assert await orgs.cache_org(org)
        await client.mset({"user:phone:1001": "15", "org:code:OLD": "3"})
        assert await users.invalidate(14, user.phone, user.email, deleted=True)
        assert await orgs.invalidate(2, org.code, org.invitation_code, deleted=True)
        await users.bulk_cache_users([user])
        await orgs.bulk_cache_orgs([org])
        assert not await users.cache_user(user)
        assert not await orgs.cache_org(org)
        assert not await client.exists("user:14", "org:2", "user:email:shared@example.org", "org:invite:NEW-2")
        assert await client.get("user:phone:1001") == "15"
        assert await client.get("org:code:OLD") == "3"
        assert await client.ttl("user:14:deleted") > 0
        assert await client.ttl("org:2:deleted") > 0


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.parametrize("reload_failed", [False, True])
async def test_avatar_commit_preserves_concurrent_tier_change(
    monkeypatch: pytest.MonkeyPatch, reload_failed: bool
) -> None:
    """Upload writes only the URL; a failed cache reload must not revert that commit."""
    original = Organization(id=2, code="S", invitation_code="OLD", school_tier="trial")
    current = Organization(id=2, code="S", invitation_code="NEW", school_tier="lite", extra_member_seats=3)
    request_db = AsyncMock()
    request_db.execute.return_value = MagicMock()
    request_db.execute.return_value.scalar_one_or_none.return_value = original
    committed_db = AsyncMock()
    committed_db.get.return_value = current
    if reload_failed:
        committed_db.get.side_effect = SQLAlchemyError("offline")
    cache = redis_org_cache.org_cache

    async def upload(*_args: object) -> str:
        assert await cache.cache_org(current)
        return "/static/org_mindmate_avatars/2/avatar.png"

    async def commit() -> None:
        current.mindmate_agent_avatar_url = original.mindmate_agent_avatar_url

    request_db.commit.side_effect = commit
    async with isolated_redis() as client:
        monkeypatch.setattr(redis_org_cache, "get_async_redis", lambda: client)
        monkeypatch.setattr(redis_org_cache, "is_redis_available", lambda: True)
        with (
            patch.object(redis_org_cache, "system_rls_session", return_value=nullcontext(committed_db)),
            patch.object(organizations, "save_mindmate_agent_avatar", side_effect=upload),
            patch.object(organizations, "finalize_mindmate_avatar_upload") as finalize,
            patch.object(organizations, "revert_mindmate_avatar_upload") as revert,
        ):
            await organizations.upload_organization_mindmate_avatar_admin(2, MagicMock(), MagicMock(), request_db, "en")
        request_db.commit.assert_awaited_once()
        request_db.rollback.assert_not_awaited()
        finalize.assert_called_once()
        revert.assert_not_called()
        assert not await client.exists("org:invite:OLD")
        if reload_failed:
            assert not await client.exists("org:2", "org:code:S")
            return
        assert await client.get("org:invite:NEW") == "2"
        with patch.object(cache, "_load_from_database", return_value=None):
            cached = await cache.get_by_id(2)
        assert cached is not None and member_limit_for_org(cached) == member_limit_for_org(current)
        assert cached.mindmate_agent_avatar_url == original.mindmate_agent_avatar_url
        assert not await cache.cache_org(original)
        assert await client.hget("org:2", "school_tier") == "lite"


@pytest.mark.asyncio
@pytest.mark.integration
async def test_late_org_publication_cannot_undo_a_newer_write(monkeypatch: pytest.MonkeyPatch) -> None:
    """A second editor commits and publishes while the first is reading PostgreSQL."""
    before = Organization(id=2, code="A", invitation_code="OLD", school_tier="trial")
    after = Organization(id=2, code="B", invitation_code="NEW", school_tier="standard")
    cache = redis_org_cache.org_cache
    db = AsyncMock()

    async def load(_model: type[Organization], org_id: int) -> Organization:
        assert org_id == 2
        if db.get.await_count == 1:
            assert await cache.write_through(after, "A", "OLD")
            return before
        return after

    db.get.side_effect = load
    async with isolated_redis() as client:
        monkeypatch.setattr(redis_org_cache, "get_async_redis", lambda: client)
        monkeypatch.setattr(redis_org_cache, "is_redis_available", lambda: True)
        assert await cache.cache_org(before)
        with patch.object(redis_org_cache, "system_rls_session", return_value=nullcontext(db)):
            assert await cache.write_through(before, "A", "OLD")
        assert await client.hget("org:2", "school_tier") == "standard"
        assert await client.get("org:code:B") == "2"
        assert not await client.exists("org:code:A", "org:invite:OLD")


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["busy", "redis", "postgres"])
async def test_loader_does_not_scan_unlocked_or_retry_per_row(failure: str) -> None:
    """Lock contention skips preload; infrastructure errors defer to on-demand reads."""
    client = MagicMock()
    lock = AsyncMock()
    client.lock.return_value = lock
    lock.acquire.return_value = failure != "busy"
    if failure == "redis":
        lock.acquire.side_effect = RedisConnectionError()
    with (
        patch.object(loader, "is_redis_available", return_value=True),
        patch.object(loader, "get_async_redis", return_value=client),
        patch.object(loader, "system_rls_session") as session,
    ):
        session.side_effect = SQLAlchemyError("offline")
        assert await loader.reload_cache_from_database() is (failure == "busy")
        if failure == "postgres":
            lock.release.assert_awaited_once()
        else:
            session.assert_not_called()
            lock.release.assert_not_awaited()
