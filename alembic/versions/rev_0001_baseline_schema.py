"""Baseline schema — captures the full table set from ORM models.

Revision ID: 0001
Revises:
Create Date: 2026-04-02

For fresh installs this creates the baseline via ``Base.metadata.create_all``.
For existing production databases run ``alembic stamp 0001`` to skip execution.
"""

from typing import Sequence, Union

from alembic import op
from models.domain.registry import Base

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the baseline tables, leaving seminar tables to later revisions."""
    bind = op.get_bind()
    # Revisions 0076–0159 create and rename the collab tables. Pre-creating
    # their final names leaves two sets of tables and conflicting indexes.
    # Highlights and drafts depend on the renamed tables and arrive in 0176/7.
    tables = [table for table in Base.metadata.sorted_tables if not table.name.startswith("mindmate_seminar_")]
    Base.metadata.create_all(bind=bind, tables=tables, checkfirst=True)


def downgrade() -> None:
    """Drop all registered ORM tables that still exist."""
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind, checkfirst=True)
