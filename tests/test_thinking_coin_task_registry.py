"""Tests for thinking coin task registry helpers."""

from __future__ import annotations

from typing import cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from services.auth.thinking_coin import task_registry as registry_mod
from services.auth.thinking_coin.task_registry import EarnTaskSnapshot
from utils.auth.thinking_coin_config import (
    THINKING_COIN_COST_CANVAS_ASSIST_DEFAULT,
    THINKING_COIN_COST_DIAGRAM_GEN_DEFAULT,
    THINKING_COIN_COST_MINDMATE_TURN_DEFAULT,
    THINKING_COIN_SIGNUP_GRANT_DEFAULT,
)


@pytest.mark.asyncio
async def test_get_cost_for_request_type_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """Spend costs fall back to code defaults when DB settings empty."""
    registry_mod.invalidate_task_cache()

    async def empty_settings(_db) -> dict[str, int]:
        return {}

    monkeypatch.setattr(registry_mod, "load_settings_map", empty_settings)
    cost = await registry_mod.get_cost_for_request_type(cast(AsyncSession, None), "mindmate")
    assert cost == THINKING_COIN_COST_MINDMATE_TURN_DEFAULT
    canvas = await registry_mod.get_cost_for_request_type(cast(AsyncSession, None), "autocomplete")
    assert canvas == THINKING_COIN_COST_CANVAS_ASSIST_DEFAULT
    kitty = await registry_mod.get_cost_for_request_type(cast(AsyncSession, None), "kitty_agent_loop")
    assert kitty == THINKING_COIN_COST_MINDMATE_TURN_DEFAULT
    wan = await registry_mod.get_cost_for_request_type(cast(AsyncSession, None), "mind_classroom_wan_batch")
    assert wan == THINKING_COIN_COST_DIAGRAM_GEN_DEFAULT
    unknown = await registry_mod.get_cost_for_request_type(cast(AsyncSession, None), "future_ai_feature")
    assert unknown == THINKING_COIN_COST_MINDMATE_TURN_DEFAULT


@pytest.mark.asyncio
async def test_get_signup_grant_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Signup grant falls back to default when unset."""
    registry_mod.invalidate_task_cache()

    async def empty_settings(_db) -> dict[str, int]:
        return {}

    monkeypatch.setattr(registry_mod, "load_settings_map", empty_settings)
    grant = await registry_mod.get_signup_grant(cast(AsyncSession, None))
    assert grant == THINKING_COIN_SIGNUP_GRANT_DEFAULT


def test_invalidate_task_cache_is_idempotent() -> None:
    """Admin save can call invalidate repeatedly without error."""
    registry_mod.invalidate_task_cache()
    registry_mod.invalidate_task_cache()


class _TaskRow:
    """Stand-in for a loaded earn-task row."""

    def __init__(self) -> None:
        """Populate the columns the snapshot copies."""
        self.id = 3
        self.slug = "daily_checkin"
        self.title = "签到"
        self.subtitle = None
        self.title_en = "Check in"
        self.subtitle_en = None
        self.reward_amount = 5
        self.monthly_cap = None
        self.handler_key = "auto_login"
        self.action_config = {"event_key": "checkin"}
        self.sort_order = 1
        self.is_active = True
        self.is_system = True


class _Rows:
    """Execute result that yields one task row."""

    def __init__(self, row: _TaskRow) -> None:
        """Hold the row and count how often the cache misses."""
        self._row = row
        self.calls = 0

    async def execute(self, _statement: object) -> "_Rows":
        """Count one cache miss and return this result."""
        self.calls += 1
        return self

    def scalars(self) -> "_Rows":
        """SQLAlchemy scalars() stand-in."""
        return self

    def all(self) -> list[_TaskRow]:
        """SQLAlchemy all() stand-in."""
        return [self._row]


@pytest.mark.asyncio
async def test_load_all_tasks_caches_copied_fields() -> None:
    """Cache keeps plain values after the source row changes."""
    registry_mod.invalidate_task_cache()
    row = _TaskRow()
    db = _Rows(row)
    try:
        loaded = await registry_mod.load_all_tasks(cast(AsyncSession, db))
        assert loaded[0] == EarnTaskSnapshot(
            id=3,
            slug="daily_checkin",
            title="签到",
            subtitle=None,
            title_en="Check in",
            subtitle_en=None,
            reward_amount=5,
            monthly_cap=None,
            handler_key="auto_login",
            action_config={"event_key": "checkin"},
            sort_order=1,
            is_active=True,
            is_system=True,
        )
        row.id = 99
        row.action_config["event_key"] = "changed"
        again = await registry_mod.load_all_tasks(cast(AsyncSession, db))
        assert again[0].id == 3
        assert again[0].action_config == {"event_key": "checkin"}
        assert db.calls == 1
    finally:
        registry_mod.invalidate_task_cache()
