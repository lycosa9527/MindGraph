"""Which naive timestamps are already UTC, and which server zones stored Beijing digits.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

# Fixed UTC+8 zones. An aware datetime written into ``timestamp without time zone``
# while one of these is the server TimeZone is stored as Beijing wall-clock digits.
PLUS_8_BOOT_TIMEZONES = frozenset(
    {
        "Asia/Shanghai",
        "Asia/Chongqing",
        "Asia/Harbin",
        "Asia/Kashgar",
        "Asia/Urumqi",
        "Asia/Macau",
        "Asia/Hong_Kong",
        "Asia/Taipei",
        "Asia/Singapore",
        "Hongkong",
        "PRC",
        "ROC",
        "Singapore",
        "Etc/GMT-8",
    }
)

# Learning Space and glasses binds strip tzinfo before insert, so the digits are UTC.
NAIVE_UTC_TABLES = frozenset(
    {
        "learning_pilot_teachers",
        "learning_classes",
        "learning_class_memberships",
        "learning_assignments",
        "learning_submissions",
        "learning_sheet_tokens",
        "learning_sheet_captures",
        "learning_sheet_copies",
        "glasses_wearer_binds",
    }
)

# These columns are written as naive UTC, or must not take the blanket eight-hour shift.
# organizations.expires_at is the end of a Beijing day (23:59:59+08). Revision 0193
# moves only that wall clock; a blanket shift would also move a true UTC instant.
NAIVE_UTC_COLUMNS = frozenset(
    {
        ("diagrams", "workshop_expires_at"),
        ("market_orders", "paid_at"),
        ("market_subscriptions", "cancelled_at"),
        ("market_subscriptions", "current_period_end"),
        ("market_subscriptions", "started_at"),
        ("market_entitlements", "expires_at"),
        ("organizations", "expires_at"),
    }
)


def boot_zone_stored_aware_clock_as_beijing(boot_val: str | None) -> bool:
    """True when a +8 server zone made aware UTC writes land as Beijing digits."""
    return (boot_val or "").strip() in PLUS_8_BOOT_TIMEZONES


def keeps_naive_utc_digits(table: str, column: str) -> bool:
    """True when this column must not be shifted back by eight hours."""
    return table in NAIVE_UTC_TABLES or (table, column) in NAIVE_UTC_COLUMNS


def org_expiry_wall_is_beijing_end_of_day(hour: int, minute: int, second: int) -> bool:
    """True for the 23:59:59 wall clock the school form stored on a +8 server."""
    return hour == 23 and minute == 59 and second == 59
