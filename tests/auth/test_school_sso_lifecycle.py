"""School login persistence and remembered-device lifecycle, without a live IdP or DB."""

from collections.abc import AsyncIterator
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from fastapi import Request, Response
from sqlalchemy import create_engine, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import Organization, User
from models.domain.registry import Base
from models.domain.school_sso import SchoolSsoIdentity
from routers.auth.school_sso import resume_school_sso
from routers.auth.session_kick import refresh_kicked_response
from services.auth.school_sso import identity, session
from services.auth.school_sso.cookie import SCHOOL_SSO_COOKIE_NAME, mint_school_sso_cookie_value
from services.auth.school_sso.oauth_profile import profile_from_userinfo
from services.auth.school_sso.org_config import load_org_sso_row, settings_from_org_row
from services.auth.school_sso.org_config_admin import save_org_sso_config
from services.auth.school_sso.types import SchoolSsoProfile

_DEVICE = "ab" * 16
_CONFIG = {
    "enabled": True,
    "slug": "gxzh",
    "authorize_url": "https://school.example/authorize",
    "token_url": "https://school.example/token",
    "userinfo_url": "https://school.example/userinfo",
    "client_id": "client",
    "client_secret": "test-value",
}


@pytest_asyncio.fixture(name="db")
async def _database(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncSession]:
    """Use real ORM transactions, with SQLite JSON for unrelated PostgreSQL preference columns."""
    engine = create_engine("sqlite://")
    compiler = engine.dialect.type_compiler_instance
    monkeypatch.setattr(compiler, "visit_JSONB", lambda *args, **kwargs: "JSON", raising=False)
    tables = ("users", "organizations", "school_sso_identities", "organization_school_sso_configs")
    with engine.begin() as connection:
        driver = connection.connection.driver_connection
        assert driver is not None
        driver.create_function("set_config", 3, lambda _key, value, _local: value)
        Base.metadata.create_all(connection, tables=[Base.metadata.tables[name] for name in tables])
    monkeypatch.setattr(identity.user_cache, "cache_user", AsyncMock())
    monkeypatch.setattr(identity, "hash_password", lambda _password: "test-only")
    async with AsyncSession(expire_on_commit=False) as db:
        db.sync_session.bind = engine
        monkeypatch.setattr(session, "system_rls_session", lambda: nullcontext(db))
        db.add_all([Organization(id=n, code=f"ORG-{n}", name=f"School {n}") for n in (7, 8)])
        await db.commit()
        yield db
    engine.dispose()


@pytest.fixture(name="sessions")
def _sessions(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Only storage and signing are external; use the actual cookie response helpers."""
    manager = MagicMock()
    manager.is_device_evicted = AsyncMock(return_value=False)
    manager.store_session = AsyncMock(return_value=True)
    manager.store_refresh_token = AsyncMock(return_value=True)
    manager.invalidate_user_sessions = AsyncMock(return_value=True)
    manager.delete_session = AsyncMock(return_value=True)
    monkeypatch.setattr(session, "get_session_manager", lambda: manager)
    monkeypatch.setattr(session, "get_refresh_token_manager", lambda: manager)
    monkeypatch.setattr(session, "issue_access_token_with_vpn_geo", AsyncMock(return_value="test-access"))
    monkeypatch.setattr(session, "create_refresh_token", lambda _uid: ("test-refresh", "test-hash"))
    monkeypatch.setattr("routers.auth.helpers.clear_token_refresh_attempts", AsyncMock())
    monkeypatch.setattr("services.auth.school_sso.cookie.get_jwt_secret", lambda: "test-key")
    return manager


def _request(cookie: str = "") -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "scheme": "https",
            "path": "/api/auth/school-sso/resume",
            "client": ("127.0.0.1", 1234),
            "headers": [(b"cookie", cookie.encode())],
        }
    )


async def _profile(db: AsyncSession, org_id: int = 7) -> SchoolSsoProfile:
    await save_org_sso_config(db, org_id, _CONFIG)
    await db.commit()
    db.expire_all()
    row = await load_org_sso_row(db, org_id)
    assert row is not None
    settings = settings_from_org_row(row, await db.get(Organization, org_id))
    assert settings is not None
    profile = profile_from_userinfo(settings, {"sub": "teacher-1", "name": "李老师"})
    assert profile is not None
    return profile


@pytest.mark.asyncio
async def test_slug_change_preserves_account_and_stays_in_organization(db: AsyncSession) -> None:
    """The old yannan account survives gxzh; another school's same subject is unrelated."""
    db.add(User(id=42, phone="sso.yannan.teacher-1", organization_id=7, password_hash="test", name="My name"))
    db.add(SchoolSsoIdentity(organization_id=7, school="yannan", subject="teacher-1", user_id=42))
    await db.commit()
    profile = await _profile(db)
    user = await identity.provision_school_sso_user(db, profile)
    assert user is not None and user.id == 42 and user.name == "My name"
    await save_org_sso_config(db, 7, {**_CONFIG, "slug": "new-name", "client_secret": None})
    await db.commit()
    other = await identity.provision_school_sso_user(db, await _profile(db, 8))
    assert other is not None and other.id != 42 and other.organization_id == 8
    row = await load_org_sso_row(db, 7)
    assert row is not None and row.client_secret == _CONFIG["client_secret"]
    settings = settings_from_org_row(row, await db.get(Organization, 7))
    assert settings is not None
    renamed = profile_from_userinfo(settings, {"sub": "teacher-1"})
    assert renamed is not None
    same = await identity.provision_school_sso_user(db, renamed)
    assert same is not None and same.id == 42
    assert len((await db.scalars(select(SchoolSsoIdentity))).all()) == 2


@pytest.mark.asyncio
async def test_ambiguous_old_bindings_are_not_merged(db: AsyncSession) -> None:
    """Never choose between two previously provisioned accounts."""
    for uid, school in enumerate(("yannan", "gxzh"), start=1):
        db.add(User(id=uid, phone=f"sso.{school}.teacher-1", organization_id=7, password_hash="test"))
        db.add(SchoolSsoIdentity(organization_id=7, school=school, subject="teacher-1", user_id=uid))
    await db.commit()
    assert await identity.provision_school_sso_user(db, await _profile(db)) is None


@pytest.mark.asyncio
async def test_login_and_resume_without_resetting_remembered_lifetime(db: AsyncSession, sessions: MagicMock) -> None:
    """A successful return uses the same device without replacing other sessions."""
    response = Response()
    user = await session.login_with_school_profile(response, _request(), await _profile(db))
    assert user is not None
    cookies = response.headers.getlist("set-cookie")
    remembered = next(value.split(";", 1)[0] for value in cookies if value.startswith(f"{SCHOOL_SSO_COOKIE_NAME}="))
    device = sessions.store_session.await_args.kwargs["device_hash"]
    restored = await resume_school_sso(_request(remembered))
    assert restored.status_code == 200
    assert b'"resumed":true' in restored.body
    sessions.invalidate_user_sessions.assert_awaited_once()
    sessions.store_session.assert_awaited_with(user.id, "test-access", device_hash=device, reject_if_evicted=True)
    assert sessions.store_refresh_token.await_args.kwargs["reject_if_evicted"]
    assert not any(value.startswith(SCHOOL_SSO_COOKIE_NAME) for value in restored.headers.getlist("set-cookie"))


@pytest.mark.asyncio
async def test_sso_lock_saves_without_an_oauth_client(db: AsyncSession) -> None:
    """Bayi and other schools can lock SSO usage before an OAuth client exists."""
    await save_org_sso_config(db, 7, {"enabled": False, "locked": True})
    await db.commit()
    org = await db.get(Organization, 7)
    assert org is not None
    assert org.sso_locked is True
    row = await load_org_sso_row(db, 7)
    assert row is not None
    assert row.enabled is False


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["disabled", "locked", "expired", "moved", "unbound", "evicted"])
async def test_resume_requires_current_enrollment(db: AsyncSession, sessions: MagicMock, change: str) -> None:
    """A stale remembered login is discarded before any new session is issued."""
    user = await identity.provision_school_sso_user(db, await _profile(db))
    assert user is not None
    org = await db.get(Organization, 7)
    assert org is not None
    if change == "disabled":
        await save_org_sso_config(db, 7, {**_CONFIG, "enabled": False})
    elif change == "locked":
        org.is_active = False
    elif change == "expired":
        org.expires_at = datetime.now(UTC) - timedelta(days=1)
    elif change == "moved":
        user.organization_id = 8
    elif change == "unbound":
        binding = await db.scalar(select(SchoolSsoIdentity))
        assert binding is not None
        await db.delete(binding)
    else:
        sessions.is_device_evicted.return_value = True
    await db.commit()
    cookie = mint_school_sso_cookie_value(user.id, "gxzh", _DEVICE)
    result = await resume_school_sso(_request(f"{SCHOOL_SSO_COOKIE_NAME}={cookie}"))
    assert b'"resumed":false' in result.body
    assert "Max-Age=0" in result.headers["set-cookie"]
    sessions.store_session.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["replacement", "access", "refresh"])
async def test_session_storage_failure_sets_no_cookies(sessions: MagicMock, failure: str) -> None:
    """Partial persistence cannot be reported as a successful login."""
    sessions.invalidate_user_sessions.return_value = failure != "replacement"
    sessions.store_session.return_value = failure != "access"
    sessions.store_refresh_token.return_value = failure != "refresh"
    response = Response()
    with pytest.raises(RuntimeError, match="replacement_failed|not_stored"):
        await session.issue_school_sso_session(response, _request(), User(id=42), "gxzh")
    assert "set-cookie" not in response.headers
    if failure == "refresh":
        sessions.delete_session.assert_awaited_once_with(42, token="test-access")
    else:
        sessions.store_refresh_token.assert_not_awaited()


def test_kick_401_carries_all_cookie_deletions() -> None:
    """The actual returned response must contain each separate Set-Cookie header."""
    response = refresh_kicked_response(_request(), 42, "127.0.0.1", {"reason": "device_kick"})
    assert response.status_code == 401
    cleared = {item.split("=", 1)[0] for item in response.headers.getlist("set-cookie") if "Max-Age=0" in item}
    assert cleared == {"access_token", "refresh_token", SCHOOL_SSO_COOKIE_NAME}
