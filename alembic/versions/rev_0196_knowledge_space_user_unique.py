"""Give each user one knowledge space so first uploads can use ON CONFLICT.

Revision ID: 0196
Revises: 0195

``KnowledgeSpace.user_id`` is unique in the ORM. Databases created by revision
0001 have ``knowledge_spaces_user_id_key``. A database stamped at 0001 can
still have only the ordinary ``ix_knowledge_spaces_user_id`` index. PostgreSQL
then rejects ``ON CONFLICT (user_id)`` and the file upload returns HTTP 500.
An invalid, deferrable, or partial unique index fails the same way.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0196"
down_revision: Union[str, None] = "0195"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_USER_ID_UNIQUE = """
    i.indisunique
    AND i.indnkeyatts = 1
    AND EXISTS (
        SELECT 1
        FROM pg_attribute AS col
        WHERE col.attrelid = t.oid
          AND col.attname = 'user_id'
          AND NOT col.attisdropped
          AND col.attnum = (string_to_array(i.indkey::text, ' '))[1]::smallint
    )
"""

_USABLE = """
    i.indisvalid
    AND i.indisready
    AND i.indimmediate
    AND i.indpred IS NULL
"""

_USABLE_USER_UNIQUE = sa.text(
    f"""
    SELECT 1
    FROM pg_index i
    JOIN pg_class t ON t.oid = i.indrelid
    WHERE t.oid = 'knowledge_spaces'::regclass
      AND {_USER_ID_UNIQUE}
      AND {_USABLE}
    LIMIT 1
    """
)

_COLLAPSE_DUPLICATE_SPACES = sa.text(
    """
    DO $$
    BEGIN
        CREATE TEMP TABLE ks_user_merge ON COMMIT DROP AS
        SELECT ranked.id AS drop_id, ranked.keep_id
        FROM (
            SELECT id,
                   first_value(id) OVER (PARTITION BY user_id ORDER BY id) AS keep_id
            FROM knowledge_spaces
        ) AS ranked
        WHERE ranked.id <> ranked.keep_id;

        IF to_regclass('knowledge_documents') IS NOT NULL THEN
            UPDATE knowledge_documents AS doc
            SET file_name = left('merged-' || doc.id::text || '-' || doc.file_name, 255)
            FROM ks_user_merge AS merge
            WHERE doc.space_id = merge.drop_id
              AND EXISTS (
                  SELECT 1
                  FROM knowledge_documents AS other
                  WHERE other.id <> doc.id
                    AND other.file_name = doc.file_name
                    AND (
                        other.space_id = merge.keep_id
                        OR other.space_id IN (
                            SELECT sibling.drop_id
                            FROM ks_user_merge AS sibling
                            WHERE sibling.keep_id = merge.keep_id
                        )
                    )
              );

            UPDATE knowledge_documents AS doc
            SET space_id = merge.keep_id
            FROM ks_user_merge AS merge
            WHERE doc.space_id = merge.drop_id;
        END IF;

        DELETE FROM knowledge_spaces AS space
        USING ks_user_merge AS merge
        WHERE space.id = merge.drop_id;
    END $$
    """
)


def _drop_user_uniques_sql(*, only_unusable: bool) -> sa.TextClause:
    unusable = f"AND NOT ({_USABLE})" if only_unusable else ""
    return sa.text(
        f"""
        DO $$
        DECLARE
            rec record;
        BEGIN
            FOR rec IN
                SELECT ns.nspname AS schema_name,
                       idx.relname AS index_name,
                       con.conname AS constraint_name
                FROM pg_index i
                JOIN pg_class t ON t.oid = i.indrelid
                JOIN pg_class idx ON idx.oid = i.indexrelid
                JOIN pg_namespace ns ON ns.oid = idx.relnamespace
                LEFT JOIN pg_constraint con ON con.conindid = i.indexrelid
                WHERE t.oid = 'knowledge_spaces'::regclass
                  AND {_USER_ID_UNIQUE}
                  {unusable}
            LOOP
                IF rec.constraint_name IS NOT NULL THEN
                    EXECUTE format(
                        'ALTER TABLE knowledge_spaces DROP CONSTRAINT %I',
                        rec.constraint_name
                    );
                ELSE
                    EXECUTE format('DROP INDEX %I.%I', rec.schema_name, rec.index_name);
                END IF;
            END LOOP;
        END $$
        """
    )


def has_usable_knowledge_space_user_unique(connection: sa.Connection) -> bool:
    """True when ON CONFLICT (user_id) can arbitrate on knowledge_spaces."""
    if connection.execute(sa.text("SELECT to_regclass('knowledge_spaces')")).scalar() is None:
        return False
    return connection.execute(_USABLE_USER_UNIQUE).first() is not None


def drop_knowledge_space_user_uniques(connection: sa.Connection, *, only_unusable: bool = True) -> None:
    """Drop unique user indexes. The repair test drops a valid one so it can seed duplicates."""
    connection.execute(_drop_user_uniques_sql(only_unusable=only_unusable))


def ensure_knowledge_space_user_unique(connection: sa.Connection) -> None:
    """Collapse duplicate spaces, then add the unique user constraint when missing."""
    if has_usable_knowledge_space_user_unique(connection):
        return
    if connection.execute(sa.text("SELECT to_regclass('knowledge_spaces')")).scalar() is None:
        return
    connection.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))
    drop_knowledge_space_user_uniques(connection, only_unusable=True)
    connection.execute(_COLLAPSE_DUPLICATE_SPACES)
    connection.execute(
        sa.text("ALTER TABLE knowledge_spaces ADD CONSTRAINT knowledge_spaces_user_id_key UNIQUE (user_id)")
    )


def upgrade() -> None:
    """Repair stamped databases. Fresh installs already have the constraint from 0001."""
    ensure_knowledge_space_user_unique(op.get_bind())


def downgrade() -> None:
    """Keep the unique user constraint. Removing it makes the first upload fail again."""
