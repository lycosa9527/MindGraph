"""HTTP gates for the school-dashboard seminar list and close."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from main import app
from routers.auth.dependencies import get_async_db_with_request_rls, get_language_dependency
from utils.auth import get_current_user

_LIST = "/api/auth/admin/stats/school/seminars"
_CLOSE = "/api/auth/admin/stats/school/seminars/sess-1/close"


def _make_user(role: str, organization_id: int | None = None, user_id: int = 1):
    """Make a lightweight actor for dependency overrides."""
    user = SimpleNamespace()
    user.id = user_id
    user.role = role
    user.organization_id = organization_id
    user.phone = "13800000000"
    return user


@pytest.fixture(name="client")
def fixture_client():
    """HTTP client bound to the app."""
    return TestClient(app)


async def _db_session_without_postgres():
    """Yield a session stand-in so these gates do not open Postgres."""
    yield AsyncMock()


@pytest.fixture(autouse=True)
def clear_dependency_overrides(monkeypatch: pytest.MonkeyPatch):
    """Clear FastAPI overrides after each test."""
    monkeypatch.setattr(
        "utils.auth.admin_scope.load_expert_invited_org_ids",
        AsyncMock(return_value=frozenset()),
    )
    app.dependency_overrides.clear()
    app.dependency_overrides[get_async_db_with_request_rls] = _db_session_without_postgres
    yield
    app.dependency_overrides.clear()


def test_teacher_forbidden(client: TestClient) -> None:
    """Teachers cannot open the school seminar list."""
    app.dependency_overrides[get_current_user] = lambda: _make_user("teacher", 42)
    app.dependency_overrides[get_language_dependency] = lambda: "en"
    response = client.get(_LIST, params={"organization_id": 42})
    assert response.status_code == 403


def test_platform_bd_forbidden(client: TestClient) -> None:
    """Teaching researchers cannot list or close school seminars."""
    app.dependency_overrides[get_current_user] = lambda: _make_user("platform_bd")
    app.dependency_overrides[get_language_dependency] = lambda: "en"
    response = client.get(_LIST, params={"organization_id": 42})
    assert response.status_code == 403
    response = client.post(_CLOSE, params={"organization_id": 42})
    assert response.status_code == 403


def test_superadmin_requires_organization_id(client: TestClient) -> None:
    """Superadmin must pick a school."""
    app.dependency_overrides[get_current_user] = lambda: _make_user("superadmin")
    app.dependency_overrides[get_language_dependency] = lambda: "en"
    response = client.get(_LIST)
    assert response.status_code == 400


def test_school_admin_cross_org_forbidden(client: TestClient) -> None:
    """A school manager cannot list another school's seminars."""
    app.dependency_overrides[get_current_user] = lambda: _make_user("school_admin", 42)
    app.dependency_overrides[get_language_dependency] = lambda: "en"
    response = client.get(_LIST, params={"organization_id": 99})
    assert response.status_code == 403


def test_school_admin_lists_own_school(client: TestClient) -> None:
    """A school manager receives the live seminar list for their school."""
    payload = {
        "seminars": [],
        "live_count": 0,
        "org_live_count": 0,
        "org_live_limit": 50,
    }
    app.dependency_overrides[get_current_user] = lambda: _make_user("school_admin", 42, user_id=7)
    app.dependency_overrides[get_language_dependency] = lambda: "en"
    with patch(
        "routers.auth.admin.school_seminars.resolve_school_dashboard_org_id_scoped",
        new=AsyncMock(return_value=42),
    ):
        with patch(
            "routers.auth.admin.school_seminars.list_school_live_seminars",
            new=AsyncMock(return_value=payload),
        ) as listed:
            response = client.get(_LIST, params={"organization_id": 42})
    assert response.status_code == 200
    assert response.json()["org_live_limit"] == 50
    listed.assert_awaited_once_with(42)


def test_close_missing_seminar_is_not_found(client: TestClient) -> None:
    """Close returns 404 when the seminar is not in the selected school."""
    app.dependency_overrides[get_current_user] = lambda: _make_user("superadmin", user_id=3)
    app.dependency_overrides[get_language_dependency] = lambda: "en"
    with patch(
        "routers.auth.admin.school_seminars.resolve_school_dashboard_org_id_scoped",
        new=AsyncMock(return_value=42),
    ):
        with patch(
            "routers.auth.admin.school_seminars.close_school_live_seminar",
            new=AsyncMock(return_value=False),
        ) as closed:
            response = client.post(_CLOSE, params={"organization_id": 42})
    assert response.status_code == 404
    closed.assert_awaited_once_with("sess-1", 3, 42)
