"""RLS for mindmate_collab_sessions and mindmate_collab_messages."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from utils.db_rls.policy_builder import (
    MINDMATE_COLLAB_LEGACY_TABLES as MINDMATE_COLLAB_TABLES,
    _create_all_policy,
    downgrade_policies_for_tables,
)

revision: str = "0077"
down_revision: Union[str, None] = "0076"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# The shared policy catalog also contains read cursors, created only in 0140.
_TABLES = ("mindmate_collab_sessions", "mindmate_collab_messages")


def upgrade() -> None:
    """Enforce tenant policies on legacy collaboration sessions and messages."""
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("mindmate_collab_sessions"):
        return
    for table, using_expr, check_expr in MINDMATE_COLLAB_TABLES:
        if table not in _TABLES:
            continue
        op.execute(sa.text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
        op.execute(sa.text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'))
        _create_all_policy(table, f"{table}_tenant", using_expr, check_expr)


def downgrade() -> None:
    """Remove tenant policies from the two legacy collaboration tables."""
    downgrade_policies_for_tables(list(_TABLES))
