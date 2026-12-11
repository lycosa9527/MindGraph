"""Published thinking-coin plans edited from the admin console.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.thinking_coin import ThinkingCoinSetting
from utils.auth.thinking_coin_config import (
    SETTING_SIGNUP_GRANT,
    THINKING_COIN_SIGNUP_GRANT_DEFAULT,
)

DEFAULT_PACK_PRICE_MINOR = 990
DEFAULT_PACK_COINS = 200
PACK_LISTING_SLUG = "thinking-coin-topup"
CATALOG_SETTING_KEY = "console_catalog"
_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
_NAME_MAX = 40
_NOTE_MAX = 80
_PLAN_MAX = 16
_PRICE_MINOR_MAX = 10_000_000
_COINS_MAX = 1_000_000
_NOT_ONE_TIME_KEYS = frozenset({"trial", "pro", "annual"})


class PlanUnavailableError(Exception):
    """The requested plan is not listed for purchase."""


@dataclass(frozen=True)
class CoinPlan:
    """One row of the published plan catalog."""

    key: str
    name: str
    note: str
    price_minor: int
    coins: int
    listed: bool

    @property
    def price_yuan(self) -> float:
        """Price in yuan, rounded to fen."""
        return self.price_minor / 100

    @property
    def purchasable(self) -> bool:
        """One-time packs can open Alipay.

        The trial row is a signup grant. Monthly and annual rows stay on the
        page as upcoming plans; they are not sold as a single coin pack.
        """
        return self.key not in _NOT_ONE_TIME_KEYS and self.listed and self.price_minor > 0 and self.coins > 0

    def as_dict(self) -> dict[str, Any]:
        """JSON stored in the console catalog."""
        return {
            "key": self.key,
            "name": self.name,
            "note": self.note,
            "price": self.price_yuan,
            "coins": self.coins,
            "listed": self.listed,
        }

    def public_dict(self) -> dict[str, Any]:
        """Payload for the upgrade page."""
        return {
            "key": self.key,
            "name": self.name,
            "note": self.note,
            "price_yuan": self.price_yuan,
            "coins": self.coins,
            "listed": self.listed,
            "purchasable": self.purchasable,
        }


def price_listing_slug(plan: CoinPlan) -> str:
    """Slug that includes the price, so an older listing is not repriced."""
    return f"tc-{plan.key}-{plan.price_minor}-{plan.coins}"[:64]


def listing_slug_for(plan: CoinPlan) -> str:
    """Preferred listing slug. The default pack reuses the original slug.

    That slug was first created for the 1-yuan test checkout. When it still
    holds a different price, checkout uses ``price_listing_slug`` instead.
    """
    if plan.key == "pack" and plan.price_minor == DEFAULT_PACK_PRICE_MINOR and plan.coins == DEFAULT_PACK_COINS:
        return PACK_LISTING_SLUG
    return price_listing_slug(plan)


def default_plans(signup_grant: int) -> list[CoinPlan]:
    """Plans shown before an admin has published a catalog."""
    grant = _bounded_int(signup_grant, default=THINKING_COIN_SIGNUP_GRANT_DEFAULT)
    return [
        CoinPlan("trial", "个人体验版", "注册时发放一次", 0, grant, True),
        CoinPlan("pack", "思维币加油包", "个人版 · 购买即到账", DEFAULT_PACK_PRICE_MINOR, DEFAULT_PACK_COINS, True),
        CoinPlan("pro", "个人专业版", "每月 800 思维币", 4900, 800, False),
        CoinPlan("annual", "个人专业版·年卡", "每月 900 思维币", 39800, 900, False),
    ]


def read_plans(raw: str | None, signup_grant: int) -> list[CoinPlan]:
    """Return saved plans, or the defaults when the catalog is missing or unusable."""
    defaults = default_plans(signup_grant)
    rows = _plan_rows(raw)
    if rows is None:
        return defaults
    by_key = {plan.key: plan for plan in defaults}
    parsed: list[CoinPlan] = []
    seen: set[str] = set()
    for item in rows:
        plan = _lenient_plan(item, by_key)
        if plan is None or plan.key in seen:
            continue
        seen.add(plan.key)
        parsed.append(plan)
    if "trial" not in seen:
        return defaults
    return parsed


def normalize_catalog_json(raw: str) -> tuple[str, int]:
    """Validate a console catalog and return compact JSON plus the trial grant."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("catalog") from exc
    if not isinstance(data, dict):
        raise ValueError("catalog")
    plans = validate_plans(data.get("plans"))
    data["plans"] = [plan.as_dict() for plan in plans]
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if len(text) > 8000:
        raise ValueError("catalog")
    trial = next(plan for plan in plans if plan.key == "trial")
    return text, trial.coins


def validate_plans(rows: object) -> list[CoinPlan]:
    """Require a unique trial row and well-formed plan fields."""
    if not isinstance(rows, list) or not rows or len(rows) > _PLAN_MAX:
        raise ValueError("plans")
    parsed = [_strict_plan(item) for item in rows]
    keys = [plan.key for plan in parsed]
    if len(keys) != len(set(keys)) or "trial" not in keys:
        raise ValueError("plans")
    return parsed


async def load_published_plans(db: AsyncSession) -> list[CoinPlan]:
    """Read the catalog under the caller's session (system RLS for buyers)."""
    grant = await _setting_int(db, SETTING_SIGNUP_GRANT, THINKING_COIN_SIGNUP_GRANT_DEFAULT)
    raw = await _setting_text(db, CATALOG_SETTING_KEY)
    return read_plans(raw, grant)


def _plan_rows(raw: str | None) -> list[object] | None:
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    rows = data.get("plans")
    if not isinstance(rows, list) or not rows:
        return None
    return rows


def _lenient_plan(item: object, defaults: dict[str, CoinPlan]) -> CoinPlan | None:
    if not isinstance(item, dict):
        return None
    key = item.get("key")
    if not isinstance(key, str) or _KEY_RE.fullmatch(key) is None:
        return None
    try:
        return _lenient_fields(item, key, defaults.get(key))
    except ValueError:
        return None


def _lenient_fields(item: dict[str, Any], key: str, base: CoinPlan | None) -> CoinPlan | None:
    name = _text(item.get("name"), _NAME_MAX)
    if not name:
        name = base.name if base is not None else None
    if not name:
        return None
    note = _text(item.get("note"), _NOTE_MAX)
    if not note:
        note = base.note if base is not None else ""
    try:
        price_minor = _price_minor(item.get("price"))
    except ValueError:
        price_minor = base.price_minor if base is not None else 0
    coins = _optional_coins(item.get("coins"))
    if coins is None:
        coins = base.coins if base is not None else 0
    listed = item.get("listed") if isinstance(item.get("listed"), bool) else None
    if listed is None:
        listed = base.listed if base is not None else False
    if key == "trial":
        return CoinPlan(key, name, note, 0, coins, True)
    return CoinPlan(key, name, note, price_minor, coins, listed)


def _strict_plan(item: object) -> CoinPlan:
    if not isinstance(item, dict):
        raise ValueError("plan")
    key = item.get("key")
    if not isinstance(key, str) or _KEY_RE.fullmatch(key) is None:
        raise ValueError("plan")
    name = _text(item.get("name"), _NAME_MAX)
    if not name:
        raise ValueError("plan")
    note = _text(item.get("note"), _NOTE_MAX)
    if note is None:
        note = ""
    price_minor = _price_minor(item.get("price"))
    coins = _optional_coins(item.get("coins"))
    if coins is None:
        raise ValueError("plan")
    listed = item.get("listed")
    if not isinstance(listed, bool):
        raise ValueError("plan")
    if key == "trial":
        if price_minor != 0:
            raise ValueError("plan")
        return CoinPlan(key, name, note, 0, coins, True)
    return CoinPlan(key, name, note, price_minor, coins, listed)


def _text(value: object, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned:
        return ""
    if len(cleaned) > limit:
        raise ValueError("plan")
    return cleaned


def _price_minor(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("price")
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError("price")
    minor = int(round(number * 100))
    if minor > _PRICE_MINOR_MAX:
        raise ValueError("price")
    return minor


def _optional_coins(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int):
        return None
    if value < 0 or value > _COINS_MAX:
        raise ValueError("coins")
    return value


def _bounded_int(value: int, *, default: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    if value < 0 or value > _COINS_MAX:
        return default
    return value


async def _setting_int(db: AsyncSession, key: str, default: int) -> int:
    row = (await db.execute(select(ThinkingCoinSetting).where(ThinkingCoinSetting.key == key))).scalar_one_or_none()
    if row is None or row.value_int is None:
        return default
    return int(row.value_int)


async def _setting_text(db: AsyncSession, key: str) -> str | None:
    row = (await db.execute(select(ThinkingCoinSetting).where(ThinkingCoinSetting.key == key))).scalar_one_or_none()
    if row is None or not row.value_text:
        return None
    return row.value_text
