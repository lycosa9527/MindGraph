"""Clear auto-filled library membership so only manual saves stay in My library.

Revision ID: 0221
Revises: 0220
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0221"
down_revision: str = "0220"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DIAGRAMS = "diagrams"
_DIAGRAM_COLUMN = "library_saved_at"
_CONVERSATIONS = "library_conversations"
_BACKFILLS = "library_conversation_backfills"


def upgrade() -> None:
    """Drop backfilled diagram and chat membership. Seminars keep their own flag."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    bind.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))

    if inspector.has_table(_DIAGRAMS):
        columns = {column["name"] for column in inspector.get_columns(_DIAGRAMS)}
        if _DIAGRAM_COLUMN in columns:
            op.execute(sa.text(f'UPDATE "{_DIAGRAMS}" SET "{_DIAGRAM_COLUMN}" = NULL'))

    if inspector.has_table(_CONVERSATIONS):
        op.execute(sa.text(f'DELETE FROM "{_CONVERSATIONS}"'))

    if inspector.has_table(_BACKFILLS):
        op.execute(sa.text(f'DELETE FROM "{_BACKFILLS}"'))


def downgrade() -> None:
    """Membership clears are not restored."""
