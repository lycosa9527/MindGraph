"""Tests for thinking coin ledger earn-task enrichment."""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock

import pytest

from models.domain.thinking_coin import ThinkingCoinLedger
from services.auth.thinking_coin.ledger_enrichment import collect_earn_task_ids, load_earn_tasks_by_ids
from services.auth.thinking_coin.task_registry import EarnTaskSnapshot


def _ledger_row(ref_type: str | None, ref_id: str | None) -> ThinkingCoinLedger:
    return cast(
        ThinkingCoinLedger,
        SimpleNamespace(ref_type=ref_type, ref_id=ref_id),
    )


def test_collect_earn_task_ids_deduplicates_and_skips_invalid() -> None:
    """Only valid earn_task refs are collected once."""
    rows = [
        _ledger_row("earn_task", "12"),
        _ledger_row("earn_task", "12"),
        _ledger_row("earn_task", "bad"),
        _ledger_row("request_type", "mindmate"),
        _ledger_row(None, None),
    ]
    assert collect_earn_task_ids(rows) == [12]


@pytest.mark.asyncio
async def test_load_earn_tasks_by_ids_returns_empty_for_no_ids() -> None:
    """Empty id list avoids a database query."""
    db = AsyncMock()
    result = await load_earn_tasks_by_ids(db, [])
    assert result == {}
    db.execute.assert_not_called()


@pytest.mark.asyncio
async def test_load_earn_tasks_by_ids_reads_snapshots(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ledger titles come from the cached snapshot, not a live ORM row."""
    snapshot = EarnTaskSnapshot(
        id=12,
        slug="daily_checkin",
        title="签到",
        subtitle=None,
        title_en="Check in",
        subtitle_en=None,
        reward_amount=1,
        monthly_cap=None,
        handler_key="auto_login",
        action_config=None,
        sort_order=0,
        is_active=True,
        is_system=True,
    )

    async def _cached(_db: object) -> list[EarnTaskSnapshot]:
        return [snapshot]

    monkeypatch.setattr(
        "services.auth.thinking_coin.ledger_enrichment.load_all_tasks",
        _cached,
    )
    result = await load_earn_tasks_by_ids(AsyncMock(), [12, 99])
    assert result == {12: snapshot}
