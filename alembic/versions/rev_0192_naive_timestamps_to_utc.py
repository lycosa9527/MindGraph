"""Shift Beijing-digit naive timestamps back to UTC on +8 servers.

Revision ID: 0192
Revises: 0191

Aware datetimes written into ``timestamp without time zone`` while the server
TimeZone was Asia/Shanghai were stored as Beijing wall-clock digits. Readers
treat those digits as UTC, so the UI showed them eight hours ahead. Connections
now force ``TimeZone=UTC``. This migration rewrites the rows that were stored
under a fixed +8 server zone. Columns that already stored a UTC wall clock are
left alone.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from utils.db_naive_utc_columns import (
    boot_zone_stored_aware_clock_as_beijing,
    keeps_naive_utc_digits,
)

revision: str = "0192"
down_revision: Union[str, None] = "0191"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_IDENT = sa.text(
    """
    SELECT c.table_name, c.column_name
    FROM information_schema.columns AS c
    JOIN information_schema.tables AS t
      ON t.table_schema = c.table_schema
     AND t.table_name = c.table_name
    WHERE c.table_schema = 'public'
      AND t.table_type = 'BASE TABLE'
      AND c.data_type = 'timestamp without time zone'
    ORDER BY c.table_name, c.column_name
    """
)


def _identifier(name: str) -> str:
    if not name.replace("_", "").isalnum() or name[0].isdigit():
        raise RuntimeError(f"refusing unexpected SQL identifier {name!r}")
    return name


def _shift(hours_sign: str) -> None:
    conn = op.get_bind()
    boot = conn.execute(sa.text("SELECT boot_val FROM pg_settings WHERE name = 'TimeZone'")).scalar()
    boot_text = str(boot) if boot is not None else None
    if not boot_zone_stored_aware_clock_as_beijing(boot_text):
        return
    rows = conn.execute(_IDENT).all()
    for table_name, column_name in rows:
        if keeps_naive_utc_digits(str(table_name), str(column_name)):
            continue
        table = _identifier(str(table_name))
        column = _identifier(str(column_name))
        conn.execute(
            sa.text(
                f'UPDATE "{table}" SET "{column}" = "{column}" {hours_sign} INTERVAL \'8 hours\' '
                f'WHERE "{column}" IS NOT NULL'
            )
        )


def upgrade() -> None:
    op.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))
    _shift("-")


def downgrade() -> None:
    _shift("+")
