"""Keep retries of a MindSchool upload reservation on one job.

Revision ID: 0218
Revises: 0217
"""

import sqlalchemy as sa
from alembic import op

revision = "0218"
down_revision = "0217"
branch_labels = None
depends_on = None

_TABLE = "training_center_jobs"
_INDEX = "uq_training_center_jobs_request"


def upgrade() -> None:
    """Leave existing jobs and older clients without a request ID."""
    inspector = sa.inspect(op.get_bind())
    if not any(column["name"] == "request_id" for column in inspector.get_columns(_TABLE)):
        op.add_column(_TABLE, sa.Column("request_id", sa.String(64), nullable=True))
    if not any(index["name"] == _INDEX for index in inspector.get_indexes(_TABLE)):
        op.create_index(_INDEX, _TABLE, ["course_id", "author_id", "request_id"], unique=True)


def downgrade() -> None:
    """Remove only request deduplication metadata."""
    op.drop_index(_INDEX, table_name=_TABLE)
    op.drop_column(_TABLE, "request_id")
