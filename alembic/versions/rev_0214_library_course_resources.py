"""Store WorkBuddy HTML course sites in My library.

Revision ID: 0214
Revises: 0213
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0214"
down_revision: str = "0213"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "library_course_resources"
_ACCESS = "user_id = rls_current_user_id() OR rls_is_panel_mode() OR rls_is_system_mode()"


def _course_rls() -> None:
    """Enable owner-scoped row-level security on saved course resources."""
    op.execute(sa.text(f'ALTER TABLE "{_TABLE}" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'ALTER TABLE "{_TABLE}" FORCE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'CREATE POLICY "{_TABLE}_select" ON "{_TABLE}" FOR SELECT USING ({_ACCESS})'))
    op.execute(sa.text(f'CREATE POLICY "{_TABLE}_write" ON "{_TABLE}" FOR INSERT WITH CHECK ({_ACCESS})'))
    op.execute(
        sa.text(f'CREATE POLICY "{_TABLE}_update" ON "{_TABLE}" FOR UPDATE USING ({_ACCESS}) WITH CHECK ({_ACCESS})')
    )
    op.execute(sa.text(f'CREATE POLICY "{_TABLE}_delete" ON "{_TABLE}" FOR DELETE USING ({_ACCESS})'))


def upgrade() -> None:
    """Create the course-resource table."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table(_TABLE):
        return
    op.create_table(
        _TABLE,
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("cos_prefix", sa.String(length=255), nullable=False),
        sa.Column("share_token", sa.String(length=48), nullable=False),
        sa.Column("entry_path", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_library_course_resources_user_updated",
        _TABLE,
        ["user_id", "updated_at"],
    )
    op.create_index(
        "uq_library_course_resources_share_token",
        _TABLE,
        ["share_token"],
        unique=True,
    )
    _course_rls()


def downgrade() -> None:
    """Drop the course-resource table."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE):
        return
    op.drop_index("uq_library_course_resources_share_token", table_name=_TABLE)
    op.drop_index("ix_library_course_resources_user_updated", table_name=_TABLE)
    op.drop_table(_TABLE)
