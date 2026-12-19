"""Add diagram share links and per-recipient edit flags.

Revision ID: 0213
Revises: 0212
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0213"
down_revision: str = "0212"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SHARES = "diagram_shares"
_LINKS = "diagram_share_links"
_LINK_ACCESS = (
    "EXISTS ("
    "SELECT 1 FROM diagrams d "
    "WHERE d.id = diagram_id AND d.user_id = rls_current_user_id()"
    ") OR rls_platform_admin_only() OR rls_is_system_mode()"
)


def _link_rls_if_missing() -> None:
    """Install share-link policies when the table exists without them."""
    bind = op.get_bind()
    existing = bind.execute(
        sa.text("SELECT policyname FROM pg_policies WHERE tablename = :table"),
        {"table": _LINKS},
    )
    names = {row[0] for row in existing}
    if f"{_LINKS}_select" in names:
        return
    _link_rls()


def _link_rls() -> None:
    """Enable owner-scoped row-level security on diagram share links."""
    op.execute(sa.text(f'ALTER TABLE "{_LINKS}" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'ALTER TABLE "{_LINKS}" FORCE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'CREATE POLICY "{_LINKS}_select" ON "{_LINKS}" FOR SELECT USING ({_LINK_ACCESS})'))
    op.execute(sa.text(f'CREATE POLICY "{_LINKS}_write" ON "{_LINKS}" FOR INSERT WITH CHECK ({_LINK_ACCESS})'))
    op.execute(
        sa.text(
            f'CREATE POLICY "{_LINKS}_update" ON "{_LINKS}" FOR UPDATE '
            f"USING ({_LINK_ACCESS}) WITH CHECK ({_LINK_ACCESS})"
        )
    )
    op.execute(sa.text(f'CREATE POLICY "{_LINKS}_delete" ON "{_LINKS}" FOR DELETE USING ({_LINK_ACCESS})'))


def upgrade() -> None:
    """Add recipient edit flags and the share-link table."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    share_columns = {column["name"] for column in inspector.get_columns(_SHARES)}
    if "can_edit" not in share_columns:
        op.add_column(
            _SHARES,
            sa.Column("can_edit", sa.Boolean(), nullable=False, server_default=sa.true()),
        )
    if "via_link" not in share_columns:
        op.add_column(
            _SHARES,
            sa.Column("via_link", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
    if inspector.has_table(_LINKS):
        _link_rls_if_missing()
        return
    op.create_table(
        _LINKS,
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("diagram_id", sa.String(length=36), nullable=False),
        sa.Column("token", sa.String(length=32), nullable=False),
        sa.Column("permission", sa.String(length=20), nullable=False, server_default="specified"),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["diagram_id"], ["diagrams.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("diagram_id", name="uq_diagram_share_links_diagram"),
        sa.UniqueConstraint("token", name="uq_diagram_share_links_token"),
    )
    _link_rls()


def downgrade() -> None:
    """Additive-only; dropping may discard share links and edit flags."""
