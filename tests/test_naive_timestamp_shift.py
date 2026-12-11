"""Naive timestamp shift: +8 servers only, and UTC-digit columns stay put."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from config.database import postgres_libpq_options
from utils.auth.datetime_compat import as_utc_naive
from utils.db_naive_utc_columns import (
    boot_zone_stored_aware_clock_as_beijing,
    keeps_naive_utc_digits,
    org_expiry_wall_is_beijing_end_of_day,
)


def test_connection_forces_utc_session() -> None:
    """Aware datetimes must keep UTC digits on a Shanghai server."""
    assert "timezone=UTC" in postgres_libpq_options()


def test_shanghai_boot_zone_needs_a_shift() -> None:
    """Asia/Shanghai stored aware UTC writes as Beijing digits."""
    assert boot_zone_stored_aware_clock_as_beijing("Asia/Shanghai") is True
    assert boot_zone_stored_aware_clock_as_beijing("UTC") is False
    assert boot_zone_stored_aware_clock_as_beijing(None) is False


def test_learning_space_and_paid_at_keep_utc_digits() -> None:
    """Writers that stripped tzinfo, and date-only expiries, are not shifted."""
    assert keeps_naive_utc_digits("learning_assignments", "due_at") is True
    assert keeps_naive_utc_digits("market_orders", "paid_at") is True
    assert keeps_naive_utc_digits("organizations", "expires_at") is True
    assert keeps_naive_utc_digits("users", "created_at") is False
    assert keeps_naive_utc_digits("diagrams", "created_at") is False
    assert keeps_naive_utc_digits("diagrams", "workshop_expires_at") is True


def test_school_expiry_end_of_beijing_day_becomes_utc_digits() -> None:
    """23:59:59+08 is the only school-expiry wall clock revision 0193 rewrites."""
    beijing = timezone(timedelta(hours=8))
    end_of_day = datetime(2027, 12, 11, 23, 59, 59, tzinfo=beijing)
    stored = as_utc_naive(end_of_day)
    assert stored == datetime(2027, 12, 11, 15, 59, 59)
    assert stored.tzinfo is None
    assert org_expiry_wall_is_beijing_end_of_day(23, 59, 59) is True
    assert org_expiry_wall_is_beijing_end_of_day(15, 59, 59) is False
    assert org_expiry_wall_is_beijing_end_of_day(0, 0, 0) is False
