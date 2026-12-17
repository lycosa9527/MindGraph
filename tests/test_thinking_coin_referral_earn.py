"""Referral earn stays quiet when thinking coins are off."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from services.auth.thinking_coin.referral_earn import try_referral_earn


@pytest.mark.asyncio
async def test_referral_earn_skipped_when_feature_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No wallet write when FEATURE_THINKING_COINS is off."""
    monkeypatch.setattr(
        "services.auth.thinking_coin.referral_earn.feature_thinking_coins_enabled",
        lambda: False,
    )
    credited, slug = await try_referral_earn(AsyncMock(), 3, 9)
    assert credited == 0
    assert slug is None
