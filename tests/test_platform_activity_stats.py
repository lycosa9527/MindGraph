"""Unit tests for platform DAU / TPD dashboard counts."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from services.admin.platform_activity_stats import (
    effective_tpd_ratio,
    empty_platform_activity_stats,
    load_platform_activity_stats,
    tokens_per_dau,
)
from utils.auth.token_stats_queries import get_beijing_today_start_utc

_TZ = timezone(timedelta(hours=8))


def test_beijing_today_start_is_utc_midnight_minus_eight() -> None:
    """Today starts at Beijing midnight, stored as naive UTC."""
    now = datetime(2026, 12, 25, 1, 15, tzinfo=_TZ)
    assert get_beijing_today_start_utc(now) == datetime(2026, 12, 24, 16, 0, 0)


def test_tokens_per_dau_and_effective_ratio() -> None:
    """Derived cards divide TPD by DAU and successful tokens by total TPD."""
    assert tokens_per_dau(5000, 10) == 500.0
    assert tokens_per_dau(100, 0) == 0.0
    assert effective_tpd_ratio(80, 100) == 80.0
    assert effective_tpd_ratio(1, 3) == 33.3
    assert effective_tpd_ratio(10, 0) == 0.0
    assert effective_tpd_ratio(120, 100) == 100.0
    assert effective_tpd_ratio(-5, 100) == 0.0


def test_empty_platform_activity_stats_are_zero() -> None:
    """Fallback payload is numeric zeros for every card."""
    payload = empty_platform_activity_stats()
    assert payload == {
        "daily_active_users": 0,
        "daily_token_consumption": 0,
        "tokens_per_dau": 0.0,
        "effective_tpd_ratio": 0.0,
    }


@pytest.mark.asyncio
async def test_load_platform_activity_stats_maps_query_counts() -> None:
    """DAU, token sums, and MindBot sums assemble the four headline cards."""
    db = AsyncMock()
    db.execute = AsyncMock(
        side_effect=[
            SimpleNamespace(scalar_one=lambda: 10),
            SimpleNamespace(one=lambda: (800, 700)),
            SimpleNamespace(one=lambda: (200, 100)),
        ]
    )
    now = datetime(2026, 12, 25, 9, 0, tzinfo=_TZ)
    payload = await load_platform_activity_stats(db, now_beijing=now)
    assert payload["daily_active_users"] == 10
    assert payload["daily_token_consumption"] == 1000
    assert payload["tokens_per_dau"] == 100.0
    assert payload["effective_tpd_ratio"] == 80.0
    assert db.execute.await_count == 3
