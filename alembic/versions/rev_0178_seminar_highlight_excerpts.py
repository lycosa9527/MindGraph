"""Allow several seminar highlights on one message, and snapshot the topic.

Revision ID: 0178
Revises: 0176

0177 on main is the seminar minutes draft. This chain starts at 0178.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0178"
down_revision: Union[str, None] = "0176"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "mindmate_seminar_highlights"
_OLD_UNIQUE = "uq_mm_seminar_highlight_message_creator"
_EXCERPT_UNIQUE = "uq_mm_seminar_highlight_excerpt"
_TOPIC = "topic"


def upgrade() -> None:
    """Drop the one-pin-per-message unique index and store the seminar topic."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE):
        return
    op.execute(sa.text(f'DROP INDEX IF EXISTS "{_OLD_UNIQUE}"'))
    columns = {col["name"] for col in inspector.get_columns(_TABLE)}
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
    """Restore one pin per message per person and drop the topic snapshot."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE):
        return
    op.execute(sa.text(f"DROP INDEX IF EXISTS {_EXCERPT_UNIQUE}"))
    columns = {col["name"] for col in inspector.get_columns(_TABLE)}
    if _TOPIC in columns:
        op.drop_column(_TABLE, _TOPIC)
    indexes = {idx["name"] for idx in inspector.get_indexes(_TABLE)}
    if _OLD_UNIQUE not in indexes:
        op.create_index(
            _OLD_UNIQUE,
            _TABLE,
            ["session_id", "message_id", "created_by_user_id"],
            unique=True,
            postgresql_where=sa.text("message_id IS NOT NULL"),
        )
