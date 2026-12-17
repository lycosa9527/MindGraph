"""Training center courses, chapters, watch clock, and certificate wording.

Revision ID: 0195
Revises: 0194
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0195"
down_revision: Union[str, None] = "0194"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ACCESS = "rls_is_system_mode()"
_TABLES = (
    "training_center_settings",
    "training_center_courses",
    "training_center_lessons",
    "training_center_chapters",
    "training_center_watches",
)


def _enable_rls(table: str) -> None:
    op.execute(sa.text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'))
    for suffix in ("select", "write", "update", "delete"):
        op.execute(sa.text(f'DROP POLICY IF EXISTS "{table}_{suffix}" ON "{table}"'))
    op.execute(sa.text(f'CREATE POLICY "{table}_select" ON "{table}" FOR SELECT USING ({_ACCESS})'))
    op.execute(sa.text(f'CREATE POLICY "{table}_write" ON "{table}" FOR INSERT WITH CHECK ({_ACCESS})'))
    op.execute(
        sa.text(f'CREATE POLICY "{table}_update" ON "{table}" FOR UPDATE USING ({_ACCESS}) WITH CHECK ({_ACCESS})')
    )
    op.execute(sa.text(f'CREATE POLICY "{table}_delete" ON "{table}" FOR DELETE USING ({_ACCESS})'))


def upgrade() -> None:
    """Create the training-center tables and the default certificate wording."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("training_center_settings"):
        op.create_table(
            "training_center_settings",
            sa.Column("id", sa.String(length=20), nullable=False),
            sa.Column("certificate_title", sa.String(length=80), nullable=False),
            sa.Column("issuer_name", sa.String(length=80), nullable=False),
            sa.Column("watch_percent", sa.Integer(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.execute(
            sa.text(
                "INSERT INTO training_center_settings (id, certificate_title, issuer_name, watch_percent) "
                "VALUES ('default', '人工智能素养培训证书', '北京思源智教科技有限公司', 90)"
            )
        )
    if not inspector.has_table("training_center_courses"):
        op.create_table(
            "training_center_courses",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("summary", sa.Text(), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False),
            sa.Column("sort_order", sa.Integer(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_training_center_courses_status", "training_center_courses", ["status"])
    if not inspector.has_table("training_center_lessons"):
        op.create_table(
            "training_center_lessons",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("course_id", sa.String(length=36), nullable=False),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("vod_media_id", sa.String(length=36), nullable=True),
            sa.Column("duration_ms", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False),
            sa.Column("sort_order", sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(["course_id"], ["training_center_courses.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["vod_media_id"], ["vod_media.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_training_center_lessons_course_id", "training_center_lessons", ["course_id"])
        op.create_index("ix_training_center_lessons_status", "training_center_lessons", ["status"])
    if not inspector.has_table("training_center_chapters"):
        op.create_table(
            "training_center_chapters",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("lesson_id", sa.String(length=36), nullable=False),
            sa.Column("title", sa.String(length=80), nullable=False),
            sa.Column("start_ms", sa.Integer(), nullable=False),
            sa.Column("sort_order", sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(["lesson_id"], ["training_center_lessons.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_training_center_chapters_lesson_id", "training_center_chapters", ["lesson_id"])
    if not inspector.has_table("training_center_watches"):
        op.create_table(
            "training_center_watches",
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("lesson_id", sa.String(length=36), nullable=False),
            sa.Column("credited_ms", sa.Integer(), nullable=False),
            sa.Column("max_position_ms", sa.Integer(), nullable=False),
            sa.Column("last_position_ms", sa.Integer(), nullable=False),
            sa.Column("last_beat_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("session_id", sa.String(length=36), nullable=False),
            sa.ForeignKeyConstraint(["lesson_id"], ["training_center_lessons.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("user_id", "lesson_id"),
        )
    inspector = sa.inspect(bind)
    for table in _TABLES:
        if inspector.has_table(table):
            _enable_rls(table)


def downgrade() -> None:
    """Drop the training-center tables."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for table in reversed(_TABLES):
        if inspector.has_table(table):
            op.execute(sa.text(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY'))
            op.drop_table(table)
