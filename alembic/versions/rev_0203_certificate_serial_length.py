"""Allow an eight-character prefix plus the new 4-4-5 certificate suffix.

Revision ID: 0203
Revises: 0202
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0203"
down_revision: str = "0202"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Widen the indexed field without changing any issued numbers."""
    with op.batch_alter_table("cert_certificates") as batch:
        batch.alter_column("public_number", existing_type=sa.String(20), type_=sa.String(24), existing_nullable=False)


def downgrade() -> None:
    """Never truncate a public number to fit the old schema."""
    db = op.get_bind()
    if db.dialect.name == "postgresql":
        db.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))
    if db.scalar(sa.text("SELECT 1 FROM cert_certificates WHERE length(public_number) > 20 LIMIT 1")):
        raise RuntimeError("Issued certificate numbers exceed the previous 20-character limit")
    with op.batch_alter_table("cert_certificates") as batch:
        batch.alter_column("public_number", existing_type=sa.String(24), type_=sa.String(20), existing_nullable=False)
