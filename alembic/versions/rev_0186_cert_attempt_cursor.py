"""One-question cursor and lease mark on certification attempts.

Revision ID: 0186
Revises: 0185
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0186"
down_revision: Union[str, None] = "0185"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add the sitting cursor. Existing open rows take their start time as the last heartbeat."""
    op.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("cert_attempts"):
        return
    columns = {column["name"] for column in inspector.get_columns("cert_attempts")}
    if "cursor" not in columns:
        op.add_column(
            "cert_attempts",
            sa.Column("cursor", sa.Integer(), nullable=False, server_default="0"),
        )
    if "seen_at" not in columns:
        op.add_column("cert_attempts", sa.Column("seen_at", sa.DateTime(timezone=True), nullable=True))
        op.execute(sa.text("UPDATE cert_attempts SET seen_at = started_at WHERE seen_at IS NULL"))


def downgrade() -> None:
    """Drop the sitting cursor."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("cert_attempts"):
        return
    columns = {column["name"] for column in inspector.get_columns("cert_attempts")}
    if "seen_at" in columns:
        op.drop_column("cert_attempts", "seen_at")
    if "cursor" in columns:
        op.drop_column("cert_attempts", "cursor")
