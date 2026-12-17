"""Tests for API key DingTalk generation usage aggregates."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from utils.auth import api_key_usage_stats, api_keys
from utils.auth.api_key_usage_stats import GENERATE_DINGTALK_ENDPOINT


def test_generate_dingtalk_endpoint_constant() -> None:
    """The aggregation filter must match the public diagram endpoint."""
    assert GENERATE_DINGTALK_ENDPOINT == "/api/generate_dingtalk"


@pytest.mark.asyncio
async def test_dingtalk_request_counts_by_api_key_id_maps_rows() -> None:
    """Map grouped request counts without another lookup per key."""
    row_a = MagicMock()
    row_a.api_key_id = 3
    row_a.request_count = 12
    row_b = MagicMock()
    row_b.api_key_id = 7
    row_b.request_count = 1

    result_mock = MagicMock()
    result_mock.all.return_value = [row_a, row_b]
    db = AsyncMock()
    db.execute = AsyncMock(return_value=result_mock)

    counts = await api_key_usage_stats.dingtalk_request_counts_by_api_key_id(db)

    assert counts == {3: 12, 7: 1}
    db.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_counter_commit_failure_is_not_replayed() -> None:
    """No request may proceed on an unconfirmed commit."""
    result = MagicMock()
    result.one_or_none.return_value = MagicMock(id=9)
    db = AsyncMock()
    db.execute.return_value = result
    db.commit.side_effect = SQLAlchemyError("lost reply")
    with pytest.raises(SQLAlchemyError):
        await api_keys.consume_api_key_request("test", db)
    db.execute.assert_awaited_once()
    db.commit.assert_awaited_once()
    db.rollback.assert_awaited_once()
