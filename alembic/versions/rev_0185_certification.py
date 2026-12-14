"""Teacher certification bank, attempts, and public numbers.

Revision ID: 0185
Revises: 0184
"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision: str = "0185"
down_revision: Union[str, None] = "0184"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ACCESS = "rls_is_system_mode()"
_TABLES = ("cert_questions", "cert_exams", "cert_attempts", "cert_certificates")


def _enable_rls(table: str) -> None:
    op.execute(sa.text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'))
    # The current catalog in 0167 includes ORM-created certification tables.
    for suffix in ("select", "write", "update", "delete"):
        op.execute(sa.text(f'DROP POLICY IF EXISTS "{table}_{suffix}" ON "{table}"'))
    op.execute(sa.text(f'CREATE POLICY "{table}_select" ON "{table}" FOR SELECT USING ({_ACCESS})'))
    op.execute(sa.text(f'CREATE POLICY "{table}_write" ON "{table}" FOR INSERT WITH CHECK ({_ACCESS})'))
    op.execute(
        sa.text(f'CREATE POLICY "{table}_update" ON "{table}" FOR UPDATE USING ({_ACCESS}) WITH CHECK ({_ACCESS})')
    )
    op.execute(sa.text(f'CREATE POLICY "{table}_delete" ON "{table}" FOR DELETE USING ({_ACCESS})'))


def upgrade() -> None:
    """Create the certification tables. The starter bank is inserted on first use."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("cert_questions"):
        op.create_table(
            "cert_questions",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("topic", sa.String(length=20), nullable=False),
            sa.Column("family_key", sa.String(length=40), nullable=False),
            sa.Column("stem", pg.JSONB(), nullable=False),
            sa.Column("choices", pg.JSONB(), nullable=False),
            sa.Column("correct_choice_id", sa.String(length=20), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_cert_questions_topic", "cert_questions", ["topic"])
        op.create_index("ix_cert_questions_status", "cert_questions", ["status"])
    if not inspector.has_table("cert_exams"):
        op.create_table(
            "cert_exams",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("title", pg.JSONB(), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="published"),
            sa.Column("pass_percent", sa.Integer(), nullable=False),
            sa.Column("time_limit_seconds", sa.Integer(), nullable=False),
            sa.Column("slots", pg.JSONB(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_cert_exams_status", "cert_exams", ["status"])
    if not inspector.has_table("cert_attempts"):
        op.create_table(
            "cert_attempts",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("exam_id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="open"),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("score_percent", sa.Integer(), nullable=True),
            sa.Column("passed", sa.Boolean(), nullable=True),
            sa.Column("pass_percent", sa.Integer(), nullable=False),
            sa.Column("paper", pg.JSONB(), nullable=False),
            sa.Column("answers", pg.JSONB(), nullable=False),
            sa.ForeignKeyConstraint(["exam_id"], ["cert_exams.id"]),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_cert_attempts_exam_id", "cert_attempts", ["exam_id"])
        op.create_index("ix_cert_attempts_user_id", "cert_attempts", ["user_id"])
        op.create_index("ix_cert_attempts_status", "cert_attempts", ["status"])
        op.create_index(
            "uq_cert_attempt_open",
            "cert_attempts",
            ["user_id", "exam_id"],
            unique=True,
            postgresql_where=sa.text("status = 'open'"),
        )
    if not inspector.has_table("cert_certificates"):
        op.create_table(
            "cert_certificates",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("public_number", sa.String(length=20), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("exam_id", sa.String(length=36), nullable=False),
            sa.Column("attempt_id", sa.String(length=36), nullable=False),
            sa.Column("holder_name", sa.String(length=100), nullable=False),
            sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
            sa.ForeignKeyConstraint(["attempt_id"], ["cert_attempts.id"]),
            sa.ForeignKeyConstraint(["exam_id"], ["cert_exams.id"]),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("public_number"),
            sa.UniqueConstraint("attempt_id"),
        )
        op.create_index("ix_cert_certificates_public_number", "cert_certificates", ["public_number"], unique=True)
        op.create_index("ix_cert_certificates_user_id", "cert_certificates", ["user_id"])
        op.create_index("ix_cert_certificates_status", "cert_certificates", ["status"])
    inspector = sa.inspect(bind)
    for table in _TABLES:
        if inspector.has_table(table):
            _enable_rls(table)


def downgrade() -> None:
    """Drop certification tables."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for table in reversed(_TABLES):
        if inspector.has_table(table):
            op.execute(sa.text(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY'))
            op.drop_table(table)
