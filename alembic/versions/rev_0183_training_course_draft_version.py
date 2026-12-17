"""Count draft saves so a second editor tab cannot overwrite newer work.

Revision ID: 0183
Revises: 0182
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0183"
down_revision: Union[str, None] = "0182"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("training_courses"):
        return
    columns = {column["name"] for column in sa.inspect(bind).get_columns("training_courses")}
    if "draft_version" not in columns:
        op.add_column(
            "training_courses",
            sa.Column("draft_version", sa.Integer(), nullable=False, server_default="0"),
        )


def downgrade() -> None:
    """Additive-only migration; downgrading risks dropping columns on legacy DBs."""
