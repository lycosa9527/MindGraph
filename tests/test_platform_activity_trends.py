"""Unit tests for platform DAU / TPD trend series assembly."""

from __future__ import annotations

import asyncio
from datetime import date, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from services.admin.platform_activity_trends import (
    build_platform_activity_trend,
    empty_token_day,
    load_platform_activity_trend,
)


def test_build_platform_activity_trend_derives_daily_cards() -> None:
    """Each metric uses the same daily DAU and TPD maps as the headline cards."""
    days = [date(2026, 12, 24), date(2026, 12, 25)]
    dau_by_day = {"2026-12-24": 10, "2026-12-25": 0}
    tpd_by_day = {
        "2026-12-24": {"total": 1000, "input": 400, "output": 600, "effective": 800},
        "2026-12-25": empty_token_day(),
    }

    dau_series = build_platform_activity_trend("dau", days, dau_by_day, tpd_by_day)
    assert dau_series == [
        {"date": "2026-12-24", "value": 10},
        {"date": "2026-12-25", "value": 0},
    ]

    tpd_series = build_platform_activity_trend("tpd", days, dau_by_day, tpd_by_day)
    assert tpd_series[0]["value"] == 1000
    assert tpd_series[0]["input"] == 400
    assert tpd_series[0]["output"] == 600
    assert tpd_series[1]["value"] == 0

    average_series = build_platform_activity_trend("tokens_per_dau", days, dau_by_day, tpd_by_day)
    assert average_series[0]["value"] == 100.0
    assert average_series[1]["value"] == 0.0

    ratio_series = build_platform_activity_trend("effective_tpd_ratio", days, dau_by_day, tpd_by_day)
    assert ratio_series[0]["value"] == 80.0
    assert ratio_series[0]["effective"] == 800
    assert ratio_series[0]["total"] == 1000
    assert ratio_series[1]["value"] == 0.0


def test_load_platform_activity_trend_skips_unused_queries() -> None:
    """DAU loads only the DAU map; TPD and ratio load only the token map."""
    days = [date(2026, 12, 25)]
    start = datetime(2026, 12, 24, 16, 0, 0)
    db = MagicMock()
    dau_mock = AsyncMock(return_value={"2026-12-25": 4})
    tpd_mock = AsyncMock(return_value={"2026-12-25": {"total": 8, "input": 3, "output": 5, "effective": 6}})

    async def run() -> None:
        with (
            patch(
                "services.admin.platform_activity_trends.load_dau_by_day",
                dau_mock,
            ),
            patch(
                "services.admin.platform_activity_trends.load_tpd_by_day",
                tpd_mock,
            ),
        ):
            dau_series = await load_platform_activity_trend(db, "dau", days, start)
            assert dau_series == [{"date": "2026-12-25", "value": 4}]
            assert dau_mock.await_count == 1
            assert tpd_mock.await_count == 0

            dau_mock.reset_mock()
            tpd_mock.reset_mock()
            tpd_series = await load_platform_activity_trend(db, "tpd", days, start)
            assert tpd_series[0]["value"] == 8
            assert dau_mock.await_count == 0
            assert tpd_mock.await_count == 1

            dau_mock.reset_mock()
            tpd_mock.reset_mock()
            ratio_series = await load_platform_activity_trend(db, "effective_tpd_ratio", days, start)
            assert ratio_series[0]["value"] == 75.0
            assert dau_mock.await_count == 0
            assert tpd_mock.await_count == 1

            dau_mock.reset_mock()
            tpd_mock.reset_mock()
            average_series = await load_platform_activity_trend(db, "tokens_per_dau", days, start)
            assert average_series[0]["value"] == 2.0
            assert dau_mock.await_count == 1
            assert tpd_mock.await_count == 1

    asyncio.run(run())
