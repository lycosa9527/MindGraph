"""Independent MindAgent conversations, materials, prompt releases and runs."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0226"
down_revision = "0225"
branch_labels = None
depends_on = None

_SCHOOL = "NULLIF(current_setting('app.organization_id', true), '')::integer"
_OWNER = f"user_id = rls_current_user_id() AND organization_id IS NOT DISTINCT FROM {_SCHOOL}"
_ADMIN = "rls_platform_admin_only()"


def _owned() -> list[sa.Column]:
    return [
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organization_id", sa.Integer, sa.ForeignKey("organizations.id", ondelete="CASCADE")),
        sa.Column("subject", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    ]


def _protect(table: str, condition: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY ma_owner ON {table} FOR ALL USING ({condition}) WITH CHECK ({condition})")


def upgrade() -> None:
    """Install private data with separate, read-only school visibility."""
    op.create_table(
        "mindagent_threads",
        *_owned(),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("diagram", JSONB, nullable=False),
        sa.Column("active_run", sa.String(32)),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_ma_threads_owner", "mindagent_threads", ["user_id", "organization_id", "updated_at"])
    op.create_table(
        "mindagent_messages",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "thread_id", sa.String(32), sa.ForeignKey("mindagent_threads.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("role", sa.String(12), nullable=False),
        sa.Column("content", sa.Text, nullable=False),
    )
    op.create_index("ix_ma_messages_thread", "mindagent_messages", ["thread_id", "position"], unique=True)
    op.create_table("mindagent_memories", *_owned(), sa.Column("content", sa.Text, nullable=False))
    op.create_index("ix_ma_memory_scope", "mindagent_memories", ["user_id", "organization_id", "subject"])
    op.create_table(
        "mindagent_sources",
        *_owned(),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("shared", sa.Boolean, nullable=False),
        sa.CheckConstraint("NOT shared OR organization_id IS NOT NULL", name="ma_school_required"),
    )
    op.create_index("ix_ma_source_scope", "mindagent_sources", ["organization_id", "subject", "user_id"])
    op.create_table(
        "mindagent_releases",
        sa.Column("version", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("templates", sa.JSON, nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("author_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "mindagent_runs",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("events", sa.JSON, nullable=False),
    )
    op.create_index("ix_ma_runs_started", "mindagent_runs", ["started_at"])
    for table in ("mindagent_threads", "mindagent_memories", "mindagent_sources"):
        _protect(table, _OWNER)
    _protect("mindagent_messages", "EXISTS (SELECT 1 FROM mindagent_threads t WHERE t.id = thread_id)")
    op.execute(
        "CREATE POLICY ma_school_read ON mindagent_sources FOR SELECT "
        f"USING (shared AND organization_id = {_SCHOOL} AND rls_current_user_id() IS NOT NULL)"
    )
    _protect("mindagent_runs", "user_id = rls_current_user_id()")
    op.execute(f"CREATE POLICY ma_monitor ON mindagent_runs FOR SELECT USING ({_ADMIN})")
    op.execute("ALTER TABLE mindagent_releases ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE mindagent_releases FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY ma_read ON mindagent_releases FOR SELECT USING (rls_current_user_id() IS NOT NULL)")
    op.execute(f"CREATE POLICY ma_publish ON mindagent_releases FOR INSERT WITH CHECK ({_ADMIN})")


def downgrade() -> None:
    """Remove only the new module's own tables."""
    for name in ("runs", "releases", "sources", "memories", "messages", "threads"):
        op.drop_table(f"mindagent_{name}")
