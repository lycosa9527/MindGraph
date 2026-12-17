"""Move school expiry 23:59:59 wall clocks back to UTC on +8 servers.

Revision ID: 0193
Revises: 0192

The school form saves the last second of a Beijing day (``T23:59:59+08:00``).
On a UTC+8 server that instant was stored as ``23:59:59`` with no offset, and
readers treat a naive timestamp as UTC, so the school stayed open eight hours
too long and the date label rolled to the next morning. New writes store the
UTC wall clock (``15:59:59``). This revision rewrites only the old end-of-day
wall clock, and only when the server boot zone is a fixed +8 zone.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from utils.db_naive_utc_columns import boot_zone_stored_aware_clock_as_beijing

revision: str = "0193"
down_revision: Union[str, None] = "0192"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SHIFT_FORWARD = sa.text(
    """
    UPDATE organizations
       SET expires_at = expires_at - INTERVAL '8 hours'
     WHERE expires_at IS NOT NULL
       AND date_trunc('second', expires_at) = expires_at
       AND EXTRACT(HOUR FROM expires_at) = 23
       AND EXTRACT(MINUTE FROM expires_at) = 59
       AND EXTRACT(SECOND FROM expires_at) = 59
    """
)

_SHIFT_BACK = sa.text(
    """
    UPDATE organizations
       SET expires_at = expires_at + INTERVAL '8 hours'
     WHERE expires_at IS NOT NULL
       AND date_trunc('second', expires_at) = expires_at
       AND EXTRACT(HOUR FROM expires_at) = 15
       AND EXTRACT(MINUTE FROM expires_at) = 59
       AND EXTRACT(SECOND FROM expires_at) = 59
    """
)


def _plus_8_server() -> bool:
    conn = op.get_bind()
    boot = conn.execute(sa.text("SELECT boot_val FROM pg_settings WHERE name = 'TimeZone'")).scalar()
    boot_text = str(boot) if boot is not None else None
    return boot_zone_stored_aware_clock_as_beijing(boot_text)


def upgrade() -> None:
    op.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))
    if _plus_8_server():
        op.get_bind().execute(_SHIFT_FORWARD)


def downgrade() -> None:
    if _plus_8_server():
        op.get_bind().execute(_SHIFT_BACK)
