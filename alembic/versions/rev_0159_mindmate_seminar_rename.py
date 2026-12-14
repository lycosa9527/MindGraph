"""Rename seminar tables off the collab prefix.

Revisions through 0158 create mindmate_collab_*. This revision renames them
and rebuilds policies whose SQL still names the old tables.

An older baseline ``create_all`` also created empty ``mindmate_seminar_*``
tables from the ORM. Those copies own indexes such as
``mindmate_seminar_sessions_pkey``, so the rename collides until the empty
copy is removed. A copy that already has rows is left in place.

Revision ID: 0159
Revises: 0158
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from utils.db_rls.policy_builder import (
    MINDMATE_COLLAB_LEGACY_FILE_CHECK,
    MINDMATE_COLLAB_LEGACY_FILE_EXPR,
    MINDMATE_COLLAB_LEGACY_TABLES,
    MINDMATE_COLLAB_MEMBER_CHECK,
    MINDMATE_COLLAB_MEMBER_EXPR,
    MINDMATE_SEMINAR_FILE_CHECK_BEFORE_VISIBILITY,
    MINDMATE_SEMINAR_FILE_EXPR_BEFORE_VISIBILITY,
    MINDMATE_SEMINAR_TABLES_BEFORE_VISIBILITY,
    _create_all_policy,
    downgrade_policies_for_tables,
)

revision: str = "0159"
down_revision: Union[str, None] = "0158"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLES = (
    "mindmate_collab_sessions",
    "mindmate_collab_messages",
    "mindmate_collab_members",
    "mindmate_collab_background_files",
    "mindmate_collab_read_cursors",
)


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _table_exists(name: str) -> bool:
    row = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT 1 FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relname = :name"
            ).bindparams(name=name)
        )
        .first()
    )
    return row is not None


def _relation_exists(name: str) -> bool:
    row = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT 1 FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relname = :name"
            ).bindparams(name=name)
        )
        .first()
    )
    return row is not None


def _referencing_tables(name: str) -> list[str]:
    rows = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT DISTINCT child.relname "
                "FROM pg_constraint fk "
                "JOIN pg_class child ON child.oid = fk.conrelid "
                "JOIN pg_class parent ON parent.oid = fk.confrelid "
                "JOIN pg_namespace n ON n.oid = child.relnamespace "
                "WHERE fk.contype = 'f' AND n.nspname = 'public' AND parent.relname = :name"
            ).bindparams(name=name)
        )
        .fetchall()
    )
    return [str(row[0]) for row in rows]


def _row_count(name: str) -> int:
    """Count rows even when FORCE ROW LEVEL SECURITY would hide them."""
    bind = op.get_bind()
    enabled, forced = bind.execute(
        sa.text(
            "SELECT c.relrowsecurity, c.relforcerowsecurity "
            "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relname = :name"
        ).bindparams(name=name)
    ).one()
    quoted = _q(name)
    if enabled:
        op.execute(sa.text(f"ALTER TABLE {quoted} DISABLE ROW LEVEL SECURITY"))
    try:
        return int(bind.execute(sa.text(f"SELECT COUNT(*) FROM {quoted}")).scalar_one())
    finally:
        if enabled:
            op.execute(sa.text(f"ALTER TABLE {quoted} ENABLE ROW LEVEL SECURITY"))
            force_sql = "FORCE ROW LEVEL SECURITY" if forced else "NO FORCE ROW LEVEL SECURITY"
            op.execute(sa.text(f"ALTER TABLE {quoted} {force_sql}"))


def _table_closure(roots: list[str], blocked: set[str]) -> list[str]:
    ordered: list[str] = []
    seen: set[str] = set()
    pending = list(roots)
    while pending:
        name = pending.pop(0)
        if name in seen or name in blocked or not _table_exists(name):
            continue
        seen.add(name)
        ordered.append(name)
        pending.extend(table for table in _referencing_tables(name) if table not in blocked)
    return ordered


def _names_for(prefix: str) -> list[str]:
    return [table.replace("mindmate_collab_", prefix) for table in _TABLES]


def duplicate_drop_side(source_rows: int, dest_rows: int, source_prefix: str, dest_prefix: str) -> str:
    """Return which empty copy to drop so ``source`` can take ``dest``'s name."""
    if source_rows and dest_rows:
        raise RuntimeError(
            "Refusing to rename seminar tables because both "
            f"{source_prefix}* ({source_rows} rows) and {dest_prefix}* ({dest_rows} rows) have data"
        )
    if dest_rows == 0:
        return "dest"
    return "source"


def _collapse_prefixed_duplicates(source_prefix: str, dest_prefix: str) -> None:
    """Drop an empty twin left by baseline ``create_all`` before renaming."""
    source_roots = _names_for(source_prefix)
    dest_roots = _names_for(dest_prefix)
    paired = zip(source_roots, dest_roots)
    if not any(_table_exists(src) and _table_exists(dst) for src, dst in paired):
        return
    source_tables = _table_closure(source_roots, set(dest_roots))
    dest_tables = _table_closure(dest_roots, set(source_roots))
    source_rows = sum(_row_count(name) for name in source_tables)
    dest_rows = sum(_row_count(name) for name in dest_tables)
    side = duplicate_drop_side(source_rows, dest_rows, source_prefix, dest_prefix)
    victims = dest_tables if side == "dest" else source_tables
    keep = set(source_tables if side == "dest" else dest_tables)
    for name in reversed(victims):
        if name in keep or not _table_exists(name):
            continue
        op.execute(sa.text(f"DROP TABLE {_q(name)}"))


def _rename_pair(old: str, new: str) -> None:
    if _table_exists(old) and not _table_exists(new):
        op.rename_table(old, new)


def _rename_indexes(source: str, target: str, short_source: str, short_target: str) -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT indexname FROM pg_indexes WHERE schemaname = 'public' "
            "AND (indexname LIKE :token OR indexname LIKE :short)"
        ).bindparams(token=f"%{source}%", short=f"%{short_source}%")
    ).fetchall()
    claimed: set[str] = set()
    for row in rows:
        old_name = str(row[0])
        new_name = old_name.replace(source, target).replace(short_source, short_target)
        if old_name == new_name or not _relation_exists(old_name):
            continue
        if new_name in claimed or _relation_exists(new_name):
            raise RuntimeError(f'Cannot rename index "{old_name}" to "{new_name}" because that name is already in use')
        op.execute(sa.text(f"ALTER INDEX {_q(old_name)} RENAME TO {_q(new_name)}"))
        claimed.add(new_name)


def _policy_specs(seminar_names: bool) -> list[tuple[str, str, str]]:
    if seminar_names:
        specs = list(MINDMATE_SEMINAR_TABLES_BEFORE_VISIBILITY)
        specs.append(("mindmate_seminar_members", MINDMATE_COLLAB_MEMBER_EXPR, MINDMATE_COLLAB_MEMBER_CHECK))
        specs.append(
            (
                "mindmate_seminar_background_files",
                MINDMATE_SEMINAR_FILE_EXPR_BEFORE_VISIBILITY,
                MINDMATE_SEMINAR_FILE_CHECK_BEFORE_VISIBILITY,
            )
        )
        return specs
    specs = list(MINDMATE_COLLAB_LEGACY_TABLES)
    specs.append(("mindmate_collab_members", MINDMATE_COLLAB_MEMBER_EXPR, MINDMATE_COLLAB_MEMBER_CHECK))
    specs.append(
        (
            "mindmate_collab_background_files",
            MINDMATE_COLLAB_LEGACY_FILE_EXPR,
            MINDMATE_COLLAB_LEGACY_FILE_CHECK,
        )
    )
    return specs


def _reapply_policies(seminar_names: bool) -> None:
    specs = _policy_specs(seminar_names)
    inspector = sa.inspect(op.get_bind())
    for table, using_expr, check_expr in specs:
        if not inspector.has_table(table):
            continue
        downgrade_policies_for_tables([table])
        op.execute(sa.text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
        op.execute(sa.text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'))
        _create_all_policy(table, f"{table}_tenant", using_expr, check_expr)


def _rename_feature_key(old: str, new: str) -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("feature_access_rules"):
        return
    op.execute(
        sa.text(
            "INSERT INTO feature_access_rules (feature_key, restrict, updated_at) "
            "SELECT :new_key, restrict, updated_at FROM feature_access_rules "
            "WHERE feature_key = :old_key "
            "ON CONFLICT (feature_key) DO NOTHING"
        ).bindparams(old_key=old, new_key=new)
    )
    for table in ("feature_access_org_grants", "feature_access_user_grants"):
        if sa.inspect(bind).has_table(table):
            op.execute(
                sa.text(f'UPDATE "{table}" SET feature_key = :new_key WHERE feature_key = :old_key').bindparams(
                    old_key=old,
                    new_key=new,
                )
            )
    op.execute(sa.text("DELETE FROM feature_access_rules WHERE feature_key = :old_key").bindparams(old_key=old))


def upgrade() -> None:
    op.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))
    _collapse_prefixed_duplicates("mindmate_collab_", "mindmate_seminar_")
    for old in _TABLES:
        _rename_pair(old, old.replace("mindmate_collab_", "mindmate_seminar_"))
    _rename_indexes("mindmate_collab", "mindmate_seminar", "mm_collab", "mm_seminar")
    _reapply_policies(True)
    _rename_feature_key("feature_mindmate_collab", "feature_mindmate_seminar")


def downgrade() -> None:
    op.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))
    _collapse_prefixed_duplicates("mindmate_seminar_", "mindmate_collab_")
    for old in reversed(_TABLES):
        _rename_pair(old.replace("mindmate_collab_", "mindmate_seminar_"), old)
    _rename_indexes("mindmate_seminar", "mindmate_collab", "mm_seminar", "mm_collab")
    _reapply_policies(False)
    _rename_feature_key("feature_mindmate_seminar", "feature_mindmate_collab")
