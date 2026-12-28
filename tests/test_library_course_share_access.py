"""Share-link expiry and unique-viewer cap for interactive pages."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from routers.auth.dependencies import get_current_user_optional
from routers.core import course_resource_pages
from routers.core.course_resource_pages import router as course_pages_router
from services.library.course_resource_share_access import (
    SHARE_EXPIRED,
    SHARE_FULL,
    course_share_block_reason,
)


def test_owner_always_opens_even_when_expired_or_full() -> None:
    """The owner is not blocked by expiry or the viewer cap."""
    now = datetime.now(UTC)
    reason = course_share_block_reason(
        owner_id=7,
        viewer_id=7,
        expires_at=now - timedelta(hours=1),
        max_viewers=1,
        already_viewed=False,
        viewer_count=10,
        now=now,
    )
    assert reason is None


def test_expired_share_blocks_other_viewers() -> None:
    """A signed-in visitor cannot open an expired share link."""
    now = datetime.now(UTC)
    reason = course_share_block_reason(
        owner_id=7,
        viewer_id=8,
        expires_at=now - timedelta(minutes=1),
        max_viewers=10,
        already_viewed=False,
        viewer_count=0,
        now=now,
    )
    assert reason == SHARE_EXPIRED


def test_existing_viewer_can_reopen_after_cap() -> None:
    """Someone who already opened the page still counts as one viewer."""
    now = datetime.now(UTC)
    reason = course_share_block_reason(
        owner_id=7,
        viewer_id=8,
        expires_at=None,
        max_viewers=10,
        already_viewed=True,
        viewer_count=10,
        now=now,
    )
    assert reason is None


def test_new_viewer_is_blocked_when_cap_is_full() -> None:
    """The eleventh unique visitor is turned away when the cap is 10."""
    now = datetime.now(UTC)
    reason = course_share_block_reason(
        owner_id=7,
        viewer_id=18,
        expires_at=None,
        max_viewers=10,
        already_viewed=False,
        viewer_count=10,
        now=now,
    )
    assert reason == SHARE_FULL


def test_expired_share_link_shows_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    """An expired share link shows the grey gate instead of the course host."""
    monkeypatch.setattr(
        course_resource_pages,
        "config",
        SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True),
    )
    user = SimpleNamespace(id=8)
    row = SimpleNamespace(id="course-1", share_token="abcdEFGH12345678")

    async def _user() -> SimpleNamespace:
        return user

    app = FastAPI()
    app.include_router(course_pages_router)
    app.dependency_overrides[get_current_user_optional] = _user
    with (
        patch(
            "routers.core.course_resource_pages.resource_by_share_token",
            AsyncMock(return_value=row),
        ),
        patch(
            "routers.core.course_resource_pages.inspect_course_share",
            AsyncMock(return_value=SHARE_EXPIRED),
        ),
        patch(
            "routers.core.course_resource_pages.check_endpoint_rate_limit",
            AsyncMock(return_value=None),
        ),
    ):
        client = TestClient(app)
        response = client.get("/c/abcdEFGH12345678", follow_redirects=False)
    assert response.status_code == 200
    assert "这份互动网页的分享链接已过期。" in response.text
    assert "background:transparent" in response.text
    assert "background:rgba(245,245,244,.5)" in response.text
    assert "toast-jump" in response.text
    assert "toast-ring-travel" in response.text
