"""Member model channel wire format.

Revision ID: 0179
Revises: 0178
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0179"
down_revision: Union[str, None] = "0178"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("users"):
        return
    columns = {column["name"] for column in sa.inspect(bind).get_columns("users")}
    if "personal_llm_api_type" not in columns:
        op.add_column("users", sa.Column("personal_llm_api_type", sa.String(length=32), nullable=True))


def downgrade() -> None:
    """Additive-only migration; downgrading risks dropping columns on legacy DBs."""
