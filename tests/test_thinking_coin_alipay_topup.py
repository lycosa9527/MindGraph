"""Thinking-coin Alipay top-up rate and one-time credit."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from services.auth.thinking_coin import alipay_topup as topup
from services.markets.alipay_common import markets_return_url
from services.markets.alipay_precreate import QR_TIMEOUT_EXPRESS, QR_TIMEOUT_SECONDS, qr_code_from_precreate_body


def test_qr_lifetime_matches_alipay_minute_units() -> None:
    """Alipay closes the code on a whole-minute timeout, so the page uses 2 minutes."""
    assert QR_TIMEOUT_EXPRESS == "2m"
    assert QR_TIMEOUT_SECONDS == 120


def test_precreate_body_returns_qr_code() -> None:
    """A successful precreate body exposes the code the buyer scans."""
    assert (
        qr_code_from_precreate_body({"code": "10000", "qr_code": " https://qr.alipay.com/bax "})
        == "https://qr.alipay.com/bax"
    )
    assert qr_code_from_precreate_body({"code": "40004", "qr_code": "https://qr.alipay.com/bax"}) is None


def test_test_rate_is_one_yuan_to_one_hundred_coins() -> None:
    """1 yuan credits 100 coins; the order amount is 100 fen."""
    assert topup.COINS_PER_YUAN == 100
    assert topup.coins_for_yuan(1) == 100
    assert topup.amount_minor_for_yuan(1) == 100
    assert topup.coins_for_amount_minor(100) == 100
    assert topup.coins_for_yuan(5) == 500
    assert topup.coins_for_amount_minor(500) == 500


def test_yuan_outside_test_range_is_rejected() -> None:
    """The test checkout only accepts 1–100 yuan."""
    with pytest.raises(ValueError):
        topup.coins_for_yuan(0)
    with pytest.raises(ValueError):
        topup.coins_for_amount_minor(10100)


def test_return_url_opens_personal_tab() -> None:
    """Paid buyers land back on the personal tab."""
    url = markets_return_url(
        "https://mg.example.com",
        order_id=9,
        return_path=topup.TOPUP_RETURN_PATH,
        extra_query={"tab": "personal"},
    )
    assert url == ("https://mg.example.com/thinking-coins/upgrade?alipay=return&tab=personal&order_id=9")


@pytest.mark.asyncio
async def test_credit_skips_when_order_already_credited() -> None:
    """A second notify for the same order does not credit again."""
    db = AsyncMock()
    db.execute = AsyncMock(return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=7)))
    order = MagicMock(id=3, user_id=1, amount_minor=100)

    credited = await topup.credit_paid_topup_order(db, order)

    assert credited == 0


@pytest.mark.asyncio
async def test_credit_uses_persistent_balance(monkeypatch: pytest.MonkeyPatch) -> None:
    """Purchased coins are not tagged as same-day check-in rewards."""
    db = AsyncMock()
    db.execute = AsyncMock(return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=None)))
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

    monkeypatch.setattr(topup, "credit_wallet", fake_credit)
    order = MagicMock(id=8, user_id=9, amount_minor=100)

    credited = await topup.credit_paid_topup_order(db, order)

    assert credited == 100
    assert captured["daily"] is False
    assert captured["reason"] == "alipay_purchase"
    assert captured["ref_type"] == "market_order"
    assert captured["ref_id"] == "8"
