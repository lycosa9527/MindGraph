"""Durable, deployment-local MindSchool authoring queue.

Revision ID: 0217
Revises: 0216
"""

import sqlalchemy as sa
from alembic import op

revision = "0217"
down_revision = "0216"
branch_labels = None
depends_on = None

_TABLE = "training_center_jobs"


def upgrade() -> None:
    """Preserve multipart and review checkpoints independently of the catalog mirror."""
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(_TABLE):
        op.create_table(
            _TABLE,
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("course_id", sa.String(36), sa.ForeignKey("training_center_courses.id"), nullable=False),
            sa.Column("author_id", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(200), nullable=False),
            sa.Column("sort_order", sa.Integer(), nullable=False),
            sa.Column("size", sa.BigInteger(), nullable=False),
            sa.Column("uploaded", sa.BigInteger(), nullable=False),
            sa.Column("upload_id", sa.Text(), nullable=False),
            sa.Column("parts", sa.JSON(), nullable=False),
            sa.Column("state", sa.String(20), nullable=False),
            sa.Column("error", sa.String(40), nullable=False),
            sa.Column("version", sa.Integer(), nullable=False),
            sa.Column("duration_ms", sa.Integer(), nullable=False),
            sa.Column("thumbnail_key", sa.String(240), nullable=False),
            sa.Column("caption_digest", sa.String(64), nullable=False),
            sa.Column("quiz_digest", sa.String(64), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_training_center_jobs_course_id", _TABLE, ["course_id"])
        op.create_index("ix_training_center_jobs_queue", _TABLE, ["state", "updated_at"])
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE training_center_jobs ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE training_center_jobs FORCE ROW LEVEL SECURITY")
        for suffix, rule in (
            ("select", "SELECT USING (rls_is_system_mode())"),
            ("write", "INSERT WITH CHECK (rls_is_system_mode())"),
            ("update", "UPDATE USING (rls_is_system_mode()) WITH CHECK (rls_is_system_mode())"),
            ("delete", "DELETE USING (rls_is_system_mode())"),
        ):
            op.execute(f"DROP POLICY IF EXISTS training_center_jobs_{suffix} ON training_center_jobs")
            op.execute(f"CREATE POLICY training_center_jobs_{suffix} ON training_center_jobs FOR {rule}")


def downgrade() -> None:
    """Drop only local production state, never published lessons."""
    op.drop_table(_TABLE)
