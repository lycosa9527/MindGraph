"""Allow any number of seminar highlights, not one or two per message.

Revision ID: 0180
Revises: 0179
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0180"
down_revision: Union[str, None] = "0179"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "mindmate_seminar_highlights"
_EXCERPT_UNIQUE = "uq_mm_seminar_highlight_excerpt"


def upgrade() -> None:
    """Drop leftover one-pin uniques, then keep only same-text dedupe."""
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(_TABLE):
        return
    op.execute(
        sa.text(
            """
            DO $$
            DECLARE
              rec RECORD;
            BEGIN
              FOR rec IN
                SELECT n.nspname AS nsp, c.conname
                FROM pg_constraint c
                JOIN pg_class t ON t.oid = c.conrelid
                JOIN pg_namespace n ON n.oid = t.relnamespace
                WHERE t.relname = 'mindmate_seminar_highlights'
                  AND c.contype = 'u'
              LOOP
                EXECUTE format(
                  'ALTER TABLE %I.%I DROP CONSTRAINT IF EXISTS %I',
                  rec.nsp,
                  'mindmate_seminar_highlights',
                  rec.conname
                );
              END LOOP;

              FOR rec IN
                SELECT n.nspname AS nsp, i.relname AS idxname
                FROM pg_index x
                JOIN pg_class i ON i.oid = x.indexrelid
                JOIN pg_class t ON t.oid = x.indrelid
                JOIN pg_namespace n ON n.oid = t.relnamespace
                WHERE t.relname = 'mindmate_seminar_highlights'
                  AND x.indisunique
                  AND NOT x.indisprimary
              LOOP
                EXECUTE format('DROP INDEX IF EXISTS %I.%I', rec.nsp, rec.idxname);
              END LOOP;
            END $$;
            """
        )
    )
    op.execute(
        sa.text(
            f"""
            CREATE UNIQUE INDEX IF NOT EXISTS {_EXCERPT_UNIQUE}
            ON {_TABLE} (
                session_id,
                created_by_user_id,
                (COALESCE(message_id, 0)),
                (md5(text))
            )
            """
        )
    )


def downgrade() -> None:
    """Keep excerpt dedupe; 0178 owns the older one-pin unique."""
    pass
