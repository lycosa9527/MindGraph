"""Store per-organization school SSO OAuth settings.

Revision ID: 0216
Revises: 0215
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0216"
down_revision: str = "0215"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "organization_school_sso_configs"
_READ = "rls_platform_admin_only()"
_WRITE = "rls_is_system_mode() OR (rls_is_panel_mode() AND rls_panel_global_read())"


def _enable_rls() -> None:
    """Keep school client secrets off ordinary tenant sessions."""
    op.execute(sa.text(f'ALTER TABLE "{_TABLE}" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'ALTER TABLE "{_TABLE}" FORCE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'DROP POLICY IF EXISTS "{_TABLE}_select" ON "{_TABLE}"'))
    op.execute(sa.text(f'DROP POLICY IF EXISTS "{_TABLE}_write" ON "{_TABLE}"'))
    op.execute(sa.text(f'DROP POLICY IF EXISTS "{_TABLE}_update" ON "{_TABLE}"'))
    op.execute(sa.text(f'DROP POLICY IF EXISTS "{_TABLE}_delete" ON "{_TABLE}"'))
    op.execute(sa.text(f'CREATE POLICY "{_TABLE}_select" ON "{_TABLE}" FOR SELECT USING ({_READ})'))
    op.execute(sa.text(f'CREATE POLICY "{_TABLE}_write" ON "{_TABLE}" FOR INSERT WITH CHECK ({_WRITE})'))
    op.execute(
        sa.text(f'CREATE POLICY "{_TABLE}_update" ON "{_TABLE}" FOR UPDATE USING ({_WRITE}) WITH CHECK ({_WRITE})')
    )
    op.execute(sa.text(f'CREATE POLICY "{_TABLE}_delete" ON "{_TABLE}" FOR DELETE USING ({_WRITE})'))


def upgrade() -> None:
    """Create the per-org school SSO config table."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE):
        op.create_table(
            _TABLE,
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("organization_id", sa.Integer(), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("slug", sa.String(length=32), nullable=True),
            sa.Column("authorize_url", sa.String(length=512), nullable=True),
            sa.Column("token_url", sa.String(length=512), nullable=True),
            sa.Column("userinfo_url", sa.String(length=512), nullable=True),
            sa.Column("client_id", sa.String(length=128), nullable=True),
            sa.Column("client_secret", sa.Text(), nullable=True),
            sa.Column("scope", sa.String(length=128), nullable=False, server_default="openid profile"),
            sa.Column("jump_url", sa.String(length=1024), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
            sa.UniqueConstraint("organization_id", name="uq_organization_school_sso_configs_org"),
            sa.UniqueConstraint("slug", name="uq_organization_school_sso_configs_slug"),
        )
        op.create_index(
            "ix_organization_school_sso_configs_organization_id",
            _TABLE,
            ["organization_id"],
        )
    _enable_rls()


def downgrade() -> None:
    """Additive-only; dropping may discard saved school SSO clients."""
