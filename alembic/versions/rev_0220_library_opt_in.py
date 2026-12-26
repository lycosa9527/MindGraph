"""Keep diagrams and chats in recent records until the user adds them to My library.

Revision ID: 0220
Revises: 0219
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0220"
down_revision: str = "0219"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DIAGRAMS = "diagrams"
_DIAGRAM_COLUMN = "library_saved_at"
_CONVERSATIONS = "library_conversations"
_BACKFILLS = "library_conversation_backfills"
_ACCESS = "user_id = rls_current_user_id() OR rls_is_panel_mode() OR rls_is_system_mode()"


def _enable_rls(table: str) -> None:
    """Enable owner-scoped row-level security."""
    op.execute(sa.text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'CREATE POLICY "{table}_select" ON "{table}" FOR SELECT USING ({_ACCESS})'))
    op.execute(sa.text(f'CREATE POLICY "{table}_write" ON "{table}" FOR INSERT WITH CHECK ({_ACCESS})'))
    op.execute(
        sa.text(f'CREATE POLICY "{table}_update" ON "{table}" FOR UPDATE USING ({_ACCESS}) WITH CHECK ({_ACCESS})')
    )
    op.execute(sa.text(f'CREATE POLICY "{table}_delete" ON "{table}" FOR DELETE USING ({_ACCESS})'))


def upgrade() -> None:
    """Add diagram library membership and conversation library tables."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if inspector.has_table(_DIAGRAMS):
        columns = {column["name"] for column in inspector.get_columns(_DIAGRAMS)}
        if _DIAGRAM_COLUMN not in columns:
            op.add_column(
                _DIAGRAMS,
                sa.Column(_DIAGRAM_COLUMN, sa.DateTime(timezone=True), nullable=True),
            )

    if not inspector.has_table(_CONVERSATIONS):
        op.create_table(
            _CONVERSATIONS,
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("conversation_id", sa.String(length=128), nullable=False),
            sa.Column("saved_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "user_id",
                "conversation_id",
                name="uq_library_conversations_user_conv",
            ),
        )
        op.create_index(
            "ix_library_conversations_user_saved",
            _CONVERSATIONS,
            ["user_id", "saved_at"],
        )
        _enable_rls(_CONVERSATIONS)

    if not inspector.has_table(_BACKFILLS):
        op.create_table(
            _BACKFILLS,
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("backfilled_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("user_id"),
        )
        _enable_rls(_BACKFILLS)


def downgrade() -> None:
    """Drop conversation library tables and the diagram membership column."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table(_BACKFILLS):
        op.drop_table(_BACKFILLS)
    if inspector.has_table(_CONVERSATIONS):
        op.drop_index("ix_library_conversations_user_saved", table_name=_CONVERSATIONS)
        op.drop_table(_CONVERSATIONS)
    if inspector.has_table(_DIAGRAMS):
        columns = {column["name"] for column in inspector.get_columns(_DIAGRAMS)}
        if _DIAGRAM_COLUMN in columns:
            op.drop_column(_DIAGRAMS, _DIAGRAM_COLUMN)
