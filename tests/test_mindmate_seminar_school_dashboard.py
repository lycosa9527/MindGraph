"""School dashboard seminar list and close stay inside the selected school."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services.features.mindmate_seminar.school_dashboard import (
    close_school_live_seminar,
    list_school_live_seminars,
)


def _session(**overrides: object) -> SimpleNamespace:
    """Build a seminar row stand-in."""
    base = {
        "id": "sess-1",
        "code": "abc-def",
        "title": "Lesson study",
        "owner_user_id": 4,
        "visibility": "organization",
        "organization_id": 9,
        "started_at": datetime(2026, 11, 30, 8, 0, tzinfo=UTC),
        "ended_at": None,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def _db_context(rows: list[object] | None = None, scalar: object | None = None) -> AsyncMock:
    """Async session whose execute returns either a list or one scalar."""
    result = MagicMock()
    result.all.return_value = rows or []
    result.scalar_one_or_none.return_value = scalar
    db = AsyncMock()
    db.execute = AsyncMock(return_value=result)
    context = AsyncMock()
    context.__aenter__.return_value = db
    context.__aexit__.return_value = None
    return context


@pytest.mark.asyncio
async def test_list_counts_school_rooms_toward_the_cap() -> None:
    """Organization rooms count toward the cap; a cross-school room is still listed."""
    org_room = _session()
    network_room = _session(
        id="sess-2",
        code="ghi-jkl",
        title="Network",
        visibility="network",
        owner_user_id=8,
    )
    context = _db_context(
        rows=[
            (org_room, "Ada", None, None),
            (network_room, None, None, "host@example.com"),
        ]
    )
    manager = MagicMock()
    manager.participant_counts_for_codes = AsyncMock(return_value={"ABC-DEF": 3, "GHI-JKL": 1})

    with (
        patch(
            "services.features.mindmate_seminar.school_dashboard.system_rls_session",
            return_value=context,
        ),
        patch(
            "services.features.mindmate_seminar.school_dashboard.get_mindmate_seminar_manager",
            return_value=manager,
        ),
    ):
        payload = await list_school_live_seminars(9)

    assert payload["live_count"] == 2
    assert payload["org_live_count"] == 1
    assert payload["org_live_limit"] == 50
    assert payload["seminars"][0]["code"] == "ABC-DEF"
    assert payload["seminars"][0]["owner_name"] == "Ada"
    assert payload["seminars"][0]["participant_count"] == 3
    assert payload["seminars"][1]["owner_name"] == "host@example.com"
    assert payload["seminars"][1]["participant_count"] == 1


@pytest.mark.asyncio
async def test_close_refuses_a_seminar_from_another_school() -> None:
    """Close does not stop a seminar whose organization is not the selected school."""
    context = _db_context(scalar=_session(organization_id=4))
    stop = AsyncMock(return_value=True)
    manager = MagicMock()
    manager.stop_session = stop

    with (
        patch(
            "services.features.mindmate_seminar.school_dashboard.system_rls_session",
            return_value=context,
        ),
        patch(
            "services.features.mindmate_seminar.school_dashboard.get_mindmate_seminar_manager",
            return_value=manager,
        ),
    ):
        closed = await close_school_live_seminar("sess-1", 7, 9)

    assert closed is False
    stop.assert_not_awaited()


@pytest.mark.asyncio
async def test_close_stops_a_live_seminar_in_the_selected_school() -> None:
    """Close ends a live seminar that belongs to the selected school."""
    context = _db_context(scalar=_session())
    stop = AsyncMock(return_value=True)
    manager = MagicMock()
    manager.stop_session = stop

    with (
        patch(
            "services.features.mindmate_seminar.school_dashboard.system_rls_session",
            return_value=context,
        ),
        patch(
            "services.features.mindmate_seminar.school_dashboard.get_mindmate_seminar_manager",
            return_value=manager,
        ),
    ):
        closed = await close_school_live_seminar("sess-1", 7, 9)

    assert closed is True
    stop.assert_awaited_once_with("sess-1", 7, reason="school_admin")
