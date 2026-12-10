"""Thinking-coin coupon redeem validation and credit path."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from services.auth.thinking_coin import coupon_redeem as redeem


def test_generate_coupon_code_shape() -> None:
    """Generated codes match the redeem shape check."""
    code = redeem.generate_coupon_code()
    assert redeem.validate_coupon_code_shape(code) == code
    assert code.startswith("MG")
    assert len(code) == 10


def test_normalize_and_validate_code_shape() -> None:
    """Codes are trimmed, de-spaced, and rejected when they contain letterspaces."""
    assert redeem.normalize_coupon_code("  ab-12  ") == "AB-12"
    assert redeem.normalize_coupon_code("mg ud wd") == "MGUDWD"
    assert redeem.validate_coupon_code_shape("pack-200") == "PACK-200"
    with pytest.raises(redeem.CouponRedeemError) as exc:
        redeem.validate_coupon_code_shape("bad code!")
    assert exc.value.code == "invalid"


@pytest.mark.asyncio
async def test_preview_returns_unused_coupon(monkeypatch: pytest.MonkeyPatch) -> None:
    """Preview validates a code without marking it redeemed."""
    coupon = MagicMock(
        id=7,
        code="GIFT-100",
        coins=100,
        status="unused",
        expires_at=None,
        redeemed_by_user_id=None,
        note="新学期礼包",
    )
    db = AsyncMock()
    db.execute = AsyncMock(return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=coupon)))

    class _Ctx:
        async def __aenter__(self) -> AsyncMock:
            return db

        async def __aexit__(self, *_args: object) -> None:
            return None

    monkeypatch.setattr(redeem, "rls_async_session", lambda _ctx: _Ctx())

    found = await redeem.preview_coupon(code="gift-100")

    assert found is coupon
    assert coupon.status == "unused"
    assert coupon.redeemed_by_user_id is None
    db.commit.assert_not_called()


@pytest.mark.asyncio
async def test_redeem_credits_persistent_balance(monkeypatch: pytest.MonkeyPatch) -> None:
    """A valid coupon credits the lasting balance, not the daily bucket."""
    coupon = MagicMock(
        id=4,
        code="PACK-200",
        coins=200,
        status="unused",
        expires_at=None,
        redeemed_by_user_id=None,
    )
    db = AsyncMock()
    db.execute = AsyncMock(return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=coupon)))
    db.commit = AsyncMock()
    captured: dict[str, object] = {}

    async def fake_credit(
        _db: object,
        user_id: int,
        amount: int,
        reason: str,
        *,
        ref_type: str | None = None,
        ref_id: str | None = None,
        daily: bool = False,
    ) -> int:
        captured.update(
            user_id=user_id,
            amount=amount,
            reason=reason,
            ref_type=ref_type,
            ref_id=ref_id,
            daily=daily,
        )
        return amount

    class _Ctx:
        async def __aenter__(self) -> AsyncMock:
            return db

        async def __aexit__(self, *_args: object) -> None:
            return None

    monkeypatch.setattr(redeem, "credit_wallet", fake_credit)
    monkeypatch.setattr(redeem, "rls_async_session", lambda _ctx: _Ctx())

    coins = await redeem.redeem_coupon(user_id=9, code="pack-200")

    assert coins == 200
    assert coupon.status == "redeemed"
    assert coupon.redeemed_by_user_id == 9
    assert captured["daily"] is False
    assert captured["reason"] == "coupon_redeem"
    assert captured["ref_type"] == "coupon"
    assert captured["ref_id"] == "4"
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_redeem_rejects_used_and_expired(monkeypatch: pytest.MonkeyPatch) -> None:
    """Used and expired coupons do not credit a wallet."""
    used = MagicMock(
        id=1,
        code="USED",
        coins=10,
        status="redeemed",
        expires_at=None,
        redeemed_by_user_id=2,
    )
    expired = MagicMock(
        id=2,
        code="OLD-CODE",
        coins=10,
        status="unused",
        expires_at=datetime.now(UTC) - timedelta(days=1),
        redeemed_by_user_id=None,
    )
    db = AsyncMock()

    class _Ctx:
        async def __aenter__(self) -> AsyncMock:
            return db

        async def __aexit__(self, *_args: object) -> None:
            return None

    monkeypatch.setattr(redeem, "rls_async_session", lambda _ctx: _Ctx())

    async def run(coupon: MagicMock, code: str, expected: str) -> None:
        db.execute = AsyncMock(return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=coupon)))
        with pytest.raises(redeem.CouponRedeemError) as exc:
            await redeem.redeem_coupon(user_id=1, code=code)
        assert exc.value.code == expected

    await run(used, "USED", "used")
    await run(expired, "OLD-CODE", "expired")
