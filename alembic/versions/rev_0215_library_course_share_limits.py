"""Add expiry, viewer caps, and unique viewers for course share links.

Revision ID: 0215
Revises: 0214
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0215"
down_revision: str = "0214"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COURSES = "library_course_resources"
_VIEWERS = "library_course_resource_viewers"
_VIEWER_ACCESS = (
    "EXISTS ("
    "SELECT 1 FROM library_course_resources r "
    "WHERE r.id = resource_id AND r.user_id = rls_current_user_id()"
    ") OR rls_platform_admin_only() OR rls_is_system_mode()"
)


def _viewer_rls() -> None:
    """Enable owner-scoped row-level security on course share viewers."""
    op.execute(sa.text(f'ALTER TABLE "{_VIEWERS}" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'ALTER TABLE "{_VIEWERS}" FORCE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'CREATE POLICY "{_VIEWERS}_select" ON "{_VIEWERS}" FOR SELECT USING ({_VIEWER_ACCESS})'))
    op.execute(sa.text(f'CREATE POLICY "{_VIEWERS}_write" ON "{_VIEWERS}" FOR INSERT WITH CHECK ({_VIEWER_ACCESS})'))
    op.execute(
        sa.text(
            f'CREATE POLICY "{_VIEWERS}_update" ON "{_VIEWERS}" FOR UPDATE '
            f"USING ({_VIEWER_ACCESS}) WITH CHECK ({_VIEWER_ACCESS})"
        )
    )
    op.execute(sa.text(f'CREATE POLICY "{_VIEWERS}_delete" ON "{_VIEWERS}" FOR DELETE USING ({_VIEWER_ACCESS})'))


def upgrade() -> None:
    """Add share-limit columns and the unique-viewer table."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    course_columns = {column["name"] for column in inspector.get_columns(_COURSES)}
    if "share_expires_at" not in course_columns:
        op.add_column(_COURSES, sa.Column("share_expires_at", sa.DateTime(timezone=True), nullable=True))
    if "share_max_viewers" not in course_columns:
        op.add_column(_COURSES, sa.Column("share_max_viewers", sa.Integer(), nullable=True))
    if inspector.has_table(_VIEWERS):
        return
    op.create_table(
        _VIEWERS,
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("resource_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("first_viewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["resource_id"], [f"{_COURSES}.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_library_course_resource_viewers_resource_user",
        _VIEWERS,
        ["resource_id", "user_id"],
        unique=True,
    )
    _viewer_rls()


def downgrade() -> None:
    """Drop share-limit columns and the unique-viewer table."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table(_VIEWERS):
        op.drop_index("uq_library_course_resource_viewers_resource_user", table_name=_VIEWERS)
        op.drop_table(_VIEWERS)
    course_columns = {column["name"] for column in inspector.get_columns(_COURSES)}
    if "share_max_viewers" in course_columns:
        op.drop_column(_COURSES, "share_max_viewers")
    if "share_expires_at" in course_columns:
        op.drop_column(_COURSES, "share_expires_at")
