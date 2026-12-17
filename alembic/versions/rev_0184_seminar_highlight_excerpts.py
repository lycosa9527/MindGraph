"""Let one seminar message hold many highlight excerpts, and snapshot the topic.

Revision ID: 0184
Revises: 0183

The one-pin-per-message index blocked a second sentence from the same reply.
Same text from the same person on the same message stays unique.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0184"
down_revision: Union[str, None] = "0183"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "mindmate_seminar_highlights"
_OLD_UNIQUE = "uq_mm_seminar_highlight_message_creator"
_EXCERPT_UNIQUE = "uq_mm_seminar_highlight_excerpt"
_TOPIC = "topic"


def upgrade() -> None:
    """Drop the one-pin unique, store the topic, and dedupe identical excerpts."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE):
        return
    op.execute(sa.text(f'DROP INDEX IF EXISTS "{_OLD_UNIQUE}"'))
    columns = {column["name"] for column in inspector.get_columns(_TABLE)}
    if _TOPIC not in columns:
        op.add_column(
            _TABLE,
            sa.Column(_TOPIC, sa.String(length=200), nullable=False, server_default=""),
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
    """Keep excerpts. Restoring one pin per message would drop rows that already exist."""
