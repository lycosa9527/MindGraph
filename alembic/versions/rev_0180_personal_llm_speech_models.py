"""Member channel speech model names.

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


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("users"):
        return
    columns = {column["name"] for column in sa.inspect(bind).get_columns("users")}
    if "personal_llm_asr_model" not in columns:
        op.add_column("users", sa.Column("personal_llm_asr_model", sa.String(length=128), nullable=True))
    if "personal_llm_tts_model" not in columns:
        op.add_column("users", sa.Column("personal_llm_tts_model", sa.String(length=128), nullable=True))


def downgrade() -> None:
    """Additive-only migration; downgrading risks dropping columns on legacy DBs."""
