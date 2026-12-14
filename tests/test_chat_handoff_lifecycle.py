"""Claim identity and terminal transitions, isolated from application services."""

from unittest.mock import AsyncMock, patch

import pytest

from services.knowledge.chat_handoff_service import (
    ChatHandoffRecord,
    claim_handoff_for_ingest,
    list_waiting_handoffs,
    load_handoff,
    mint_handoff_code,
    update_handoff_status,
)
from tests.isolated_redis import isolated_redis


@pytest.mark.asyncio
@pytest.mark.parametrize(("user_id", "package_id"), [(7, 3), (7, 9), (8, 3)])
async def test_late_completion_cannot_change_reissued_code(user_id: int, package_id: int) -> None:
    """Even a second ingest for the same owner and package has a distinct claim."""
    async with isolated_redis() as redis:
        with (
            patch("services.redis.redis_async_ops.get_async_redis", return_value=redis),
            patch("services.redis.redis_async_ops._is_redis_available", return_value=True),
            patch("services.redis.redis_async_ops._breaker_enabled", return_value=False),
            patch("services.knowledge.chat_handoff_service._generate_code", return_value="123456"),
            patch("services.knowledge.chat_handoff_service.publish_handoff_status") as publish,
        ):
            code = await mint_handoff_code(7, 3)
            first = await claim_handoff_for_ingest(code, 7)
            assert first is not None
            assert await claim_handoff_for_ingest(code, 7) is None
            await redis.expire(f"chat_handoff:{code}", 0)
            assert not await update_handoff_status(first, "done", 10)
            assert await load_handoff(code) is None

            assert await mint_handoff_code(user_id, package_id) == code
            assert not await update_handoff_status(first, "failed")
            assert [item.code for item in await list_waiting_handoffs(user_id)] == [code]
            second = await claim_handoff_for_ingest(code, user_id)
            assert second is not None
            assert not await update_handoff_status(first, "done", 10)
            assert not await update_handoff_status(first, "failed")
            publish.assert_not_awaited()

            assert await update_handoff_status(second, "done", 20)
            assert not await update_handoff_status(second, "failed")
            assert not await update_handoff_status(second, "done", 30)
            assert await load_handoff(code) == ChatHandoffRecord(
                user_id=user_id, package_id=package_id, status="done", document_id=20
            )
            publish.assert_awaited_once_with(code, "done", package_id, 20)


@pytest.mark.asyncio
async def test_failure_is_terminal() -> None:
    """A late success cannot undo an already published ingest failure."""
    async with isolated_redis() as redis:
        with (
            patch("services.redis.redis_async_ops.get_async_redis", return_value=redis),
            patch("services.redis.redis_async_ops._is_redis_available", return_value=True),
            patch("services.redis.redis_async_ops._breaker_enabled", return_value=False),
            patch("services.knowledge.chat_handoff_service.publish_handoff_status") as publish,
        ):
            code = await mint_handoff_code(7, 3)
            claim = await claim_handoff_for_ingest(code, 7)
            assert claim is not None
            assert await update_handoff_status(claim, "failed")
            assert not await update_handoff_status(claim, "done", 10)
            assert await load_handoff(code) == ChatHandoffRecord(user_id=7, package_id=3, status="failed")
            publish.assert_awaited_once_with(code, "failed", 3, None)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "raw",
    [
        "{",
        "[]",
        "null",
        '{"user_id":7,"package_id":3}',
        '{"user_id":7,"package_id":3,"status":"unknown"}',
        '{"user_id":7,"package_id":3,"status":"waiting","nonce":[]}',
        '{"user_id":7,"package_id":3,"status":"waiting","document_id":5}',
        '{"user_id":7,"package_id":3,"status":"done","document_id":"broken"}',
        '{"user_id":7,"package_id":true,"status":"waiting"}',
        '{"user_id":7,"package_id":1e400,"status":"waiting"}',
    ],
)
async def test_bad_record_is_neither_readable_nor_claimable(raw: str) -> None:
    """Malformed records behave like missing records and never transition."""
    with patch("services.knowledge.chat_handoff_service.AsyncRedisOps", new_callable=AsyncMock) as ops:
        ops.get.return_value = raw
        assert await load_handoff("123456") is None
        assert await claim_handoff_for_ingest("123456", 7) is None
        ops.compare_and_set_with_ttl.assert_not_awaited()
