"""Store the artwork color chosen for each MindMate conversation folder.

Revision ID: 0210
Revises: 0209
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0210"
down_revision: str = "0209"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "mindmate_folders"
_PLACEMENTS = "mindmate_conversation_folders"
_COLUMN = "style"
_ACCESS = "user_id = rls_current_user_id() OR rls_is_panel_mode() OR rls_is_system_mode()"


def _folder_rls(table: str) -> None:
    """Enable owner-scoped row-level security on a MindMate folder table."""
    op.execute(sa.text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'CREATE POLICY "{table}_select" ON "{table}" FOR SELECT USING ({_ACCESS})'))
    op.execute(sa.text(f'CREATE POLICY "{table}_write" ON "{table}" FOR INSERT WITH CHECK ({_ACCESS})'))
    op.execute(
        sa.text(f'CREATE POLICY "{table}_update" ON "{table}" FOR UPDATE USING ({_ACCESS}) WITH CHECK ({_ACCESS})')
    )
    op.execute(sa.text(f'CREATE POLICY "{table}_delete" ON "{table}" FOR DELETE USING ({_ACCESS})'))


def _ensure_folder_tables(inspector: sa.Inspector) -> None:
    """Create folder tables when an earlier revision was stamped without them."""
    if not inspector.has_table(_TABLE):
        op.create_table(
            _TABLE,
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=100), nullable=False),
            sa.Column(_COLUMN, sa.String(length=16), nullable=False, server_default="blue"),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_mindmate_folders_user_sort", _TABLE, ["user_id", "sort_order"])
        _folder_rls(_TABLE)

    if not inspector.has_table(_PLACEMENTS):
        op.create_table(
            _PLACEMENTS,
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("conversation_id", sa.String(length=128), nullable=False),
            sa.Column("folder_id", sa.String(length=36), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["folder_id"], [f"{_TABLE}.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("user_id", "conversation_id", name="uq_mindmate_conv_folder_user_conv"),
        )
        op.create_index("ix_mindmate_conv_folder_folder", _PLACEMENTS, ["folder_id"])
        _folder_rls(_PLACEMENTS)


def upgrade() -> None:
    """Existing folders keep the default blue artwork."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    _ensure_folder_tables(inspector)
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE):
        return
    columns = {column["name"] for column in inspector.get_columns(_TABLE)}
    if _COLUMN in columns:
        return
    op.add_column(
        _TABLE,
        sa.Column(_COLUMN, sa.String(length=16), nullable=False, server_default="blue"),
    )


def downgrade() -> None:
    """Drop the folder artwork color."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE):
        return
    columns = {column["name"] for column in inspector.get_columns(_TABLE)}
    if _COLUMN not in columns:
        return
    op.drop_column(_TABLE, _COLUMN)
