"""Published thinking-coin plan catalog."""

from __future__ import annotations

import json

import pytest

from services.auth.thinking_coin.plan_catalog import (
    CoinPlan,
    default_plans,
    listing_slug_for,
    normalize_catalog_json,
    read_plans,
)


def test_default_pack_matches_the_live_quote() -> None:
    """A catalog that has never been published still sells 9.9 yuan for 200 coins."""
    pack = next(plan for plan in default_plans(200) if plan.key == "pack")
    assert pack.price_minor == 990
    assert pack.coins == 200
    assert pack.purchasable is True
    assert listing_slug_for(pack) == "thinking-coin-topup"


def test_changed_price_uses_its_own_listing() -> None:
    """Editing the pack must not reuse the listing older orders already paid."""
    changed = CoinPlan("pack", "思维币加油包", "到账", 1990, 300, True)
    assert listing_slug_for(changed) == "tc-pack-1990-300"


def test_normalize_keeps_a_custom_plan_and_the_trial_grant() -> None:
    """Publish stores the edited name, price, and the trial coin amount."""
    raw = json.dumps(
        {
            "plans": [
                {"key": "trial", "name": "体验", "note": "一次", "price": 0, "coins": 80, "listed": True},
                {"key": "pack", "name": "加油", "note": "", "price": 9.9, "coins": 200, "listed": True},
                {"key": "plan_extra", "name": "加量", "note": "到账", "price": 19.9, "coins": 500, "listed": True},
            ],
            "spend": ["daily"],
        }
    )
    text, grant = normalize_catalog_json(raw)
    saved = json.loads(text)
    assert grant == 80
    assert saved["spend"] == ["daily"]
    extra = next(plan for plan in saved["plans"] if plan["key"] == "plan_extra")
    assert extra["price"] == 19.9
    assert extra["coins"] == 500
    assert read_plans(text, 200)[0].coins == 80


def test_trial_cannot_be_priced() -> None:
    """The signup plan is not a product."""
    raw = json.dumps(
        {"plans": [{"key": "trial", "name": "体验", "note": "", "price": 9.9, "coins": 10, "listed": True}]}
    )
    with pytest.raises(ValueError):
        normalize_catalog_json(raw)


def test_subscription_rows_are_not_sold_as_a_pack() -> None:
    """Listing monthly or annual must not open a one-time Alipay checkout."""
    pro = CoinPlan("pro", "专业", "每月", 4900, 800, True)
    annual = CoinPlan("annual", "年度", "每年", 39800, 900, True)
    assert pro.purchasable is False
    assert annual.purchasable is False


def test_broken_catalog_suspends_sales() -> None:
    """Corruption must not re-enable a hidden pack or replace a custom price."""
    plans = read_plans("{", 200)
    assert [plan.key for plan in plans] == ["trial"]
    assert plans[0].coins == 200


@pytest.mark.parametrize("price", [9.999, 1e308, -1, 100000.01, True])
def test_reject_invalid_price_without_rounding(price: object) -> None:
    """Never round a partial fen or accept an out-of-range price."""
    plans = [plan.as_dict() for plan in default_plans(200)]
    plans[1]["price"] = price
    raw = json.dumps({"plans": plans})
    with pytest.raises(ValueError):
        normalize_catalog_json(raw)
    assert not any(plan.purchasable for plan in read_plans(raw, 200))
