"""Clear chat library membership copied back by the old conversation backfill.

Revision ID: 0217
Revises: 0216
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0217"
down_revision: str = "0216"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CONVERSATIONS = "library_conversations"
_BACKFILLS = "library_conversation_backfills"


def upgrade() -> None:
    """Drop conversation membership that the one-time backfill wrote again."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    bind.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))

    if inspector.has_table(_CONVERSATIONS):
        op.execute(sa.text(f'DELETE FROM "{_CONVERSATIONS}"'))

    if inspector.has_table(_BACKFILLS):
        op.execute(sa.text(f'DELETE FROM "{_BACKFILLS}"'))


def downgrade() -> None:
    """Membership clears are not restored."""
