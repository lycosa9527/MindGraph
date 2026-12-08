"""Keep a saved member channel while MindGraph's own models are in use.

Revision ID: 0181
Revises: 0180
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0181"
down_revision: Union[str, None] = "0180"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("users"):
        return
    columns = {column["name"] for column in sa.inspect(bind).get_columns("users")}
    if "personal_llm_paused" not in columns:
        op.add_column(
            "users",
            sa.Column(
                "personal_llm_paused",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
        )


def downgrade() -> None:
    """Additive-only migration; downgrading risks dropping columns on legacy DBs."""
