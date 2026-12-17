"""Keep the MindSchool design with each issued certificate.

Revision ID: 0202
Revises: 0201
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0202"
down_revision: str = "0201"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SETTINGS = "training_center_settings"
_ISSUED = "cert_certificates"


def upgrade() -> None:
    """Preserve the wording in use before the first template edit; never renumber."""
    op.add_column(_SETTINGS, sa.Column("template_id", sa.String(16), nullable=False, server_default="classic"))
    op.add_column(_SETTINGS, sa.Column("serial_prefix", sa.String(8), nullable=False, server_default="MG-T"))
    op.add_column(_ISSUED, sa.Column("certificate_title", sa.String(80)))
    op.add_column(_ISSUED, sa.Column("issuer_name", sa.String(80)))
    op.add_column(_ISSUED, sa.Column("template_id", sa.String(16)))
    db = op.get_bind()
    if db.dialect.name == "postgresql":
        db.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))
    db.execute(
        sa.text(
            """UPDATE cert_certificates
               SET certificate_title = COALESCE(
                     (SELECT certificate_title FROM training_center_settings WHERE id = 'default'),
                     '人工智能素养培训证书'),
                   issuer_name = COALESCE(
                     (SELECT issuer_name FROM training_center_settings WHERE id = 'default'),
                     '北京思源智教科技有限公司'),
                   template_id = 'classic'
               WHERE exam_id = '6f2a1c90-ce01-4000-8000-00000000ce01'"""
        )
    )


def downgrade() -> None:
    """Remove design fields without changing certificate numbers."""
    for column in ("template_id", "issuer_name", "certificate_title"):
        op.drop_column(_ISSUED, column)
    op.drop_column(_SETTINGS, "serial_prefix")
    op.drop_column(_SETTINGS, "template_id")
