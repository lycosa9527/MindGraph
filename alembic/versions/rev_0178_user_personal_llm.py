"""Member OpenAI-compatible model channel.

Revision ID: 0178
Revises: 0177
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0178"
down_revision: Union[str, None] = "0177"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _user_column_names(conn) -> set[str]:
    return {column["name"] for column in sa.inspect(conn).get_columns("users")}


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("users"):
        return
    columns = _user_column_names(bind)
    if "personal_llm_provider" not in columns:
        op.add_column("users", sa.Column("personal_llm_provider", sa.String(length=32), nullable=True))
    if "personal_llm_base_url" not in columns:
        op.add_column("users", sa.Column("personal_llm_base_url", sa.String(length=512), nullable=True))
    if "personal_llm_api_key" not in columns:
        op.add_column("users", sa.Column("personal_llm_api_key", sa.Text(), nullable=True))
    if "personal_llm_model" not in columns:
        op.add_column("users", sa.Column("personal_llm_model", sa.String(length=128), nullable=True))


def downgrade() -> None:
    """Additive-only migration; downgrading risks dropping columns on legacy DBs."""
