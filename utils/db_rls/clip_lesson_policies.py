"""Organization-only clip teaching: non-student viewers and school-admin editors."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

_MEMBER = (
    "rls_mode() = 'authenticated' AND rls_current_user_id() IS NOT NULL "
    "AND organization_id = rls_current_org_id() AND rls_setting_text('app.role') NOT IN ('', 'student')"
)
_ADMIN = "rls_setting_text('app.role') = 'school_admin'"
LESSON_READ = f"rls_is_system_mode() OR ({_MEMBER})"
LESSON_INSERT = f"rls_is_system_mode() OR ({_MEMBER} AND {_ADMIN} AND owner_id = rls_current_user_id())"
LESSON_WRITE = f"rls_is_system_mode() OR ({_MEMBER} AND {_ADMIN})"
# The subquery is itself subject to the parent lesson's SELECT policy.
_VISIBLE = "EXISTS (SELECT 1 FROM clip_lessons l WHERE l.id = lesson_id)"
CHILD_READ = f"rls_is_system_mode() OR {_VISIBLE}"
CHILD_WRITE = f"rls_is_system_mode() OR ({_VISIBLE} AND {_ADMIN})"
COMMENT_INSERT = f"rls_is_system_mode() OR ({_VISIBLE} AND user_id = rls_current_user_id())"
COMMENT_UPDATE = f"rls_is_system_mode() OR ({_VISIBLE} AND (user_id = rls_current_user_id() OR {_ADMIN}))"

_TIMELINES = ("clip_lesson_chapters", "clip_lesson_slices")
_TABLES = ("clip_lessons", *_TIMELINES, "clip_lesson_comments")


def _enable(table: str) -> bool:
    if not sa.inspect(op.get_bind()).has_table(table):
        return False
    op.execute(sa.text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'))
    return True


def _policy(table: str, suffix: str, command: str, expression: str, *, check: bool) -> None:
    # The catalog refresh in 0167 also runs on fresh ORM-created clip tables.
    op.execute(sa.text(f'DROP POLICY IF EXISTS "{table}_{suffix}" ON "{table}"'))
    if check and command == "INSERT":
        op.execute(sa.text(f'CREATE POLICY "{table}_{suffix}" ON "{table}" FOR INSERT WITH CHECK ({expression})'))
        return
    if check and command == "UPDATE":
        op.execute(
            sa.text(
                f'CREATE POLICY "{table}_{suffix}" ON "{table}" '
                f"FOR UPDATE USING ({expression}) WITH CHECK ({expression})"
            )
        )
        return
    op.execute(sa.text(f'CREATE POLICY "{table}_{suffix}" ON "{table}" FOR {command} USING ({expression})'))


def install_clip_lesson_policies() -> None:
    """Create the current policies. Skips a table that is not created yet."""
    if _enable("clip_lessons"):
        _policy("clip_lessons", "select", "SELECT", LESSON_READ, check=False)
        _policy("clip_lessons", "write", "INSERT", LESSON_INSERT, check=True)
        _policy("clip_lessons", "update", "UPDATE", LESSON_WRITE, check=True)
        _policy("clip_lessons", "delete", "DELETE", LESSON_WRITE, check=False)
    for table in _TIMELINES:
        if _enable(table):
            _policy(table, "select", "SELECT", CHILD_READ, check=False)
            _policy(table, "write", "INSERT", CHILD_WRITE, check=True)
            _policy(table, "update", "UPDATE", CHILD_WRITE, check=True)
            _policy(table, "delete", "DELETE", CHILD_WRITE, check=False)
    if _enable("clip_lesson_comments"):
        _policy("clip_lesson_comments", "select", "SELECT", CHILD_READ, check=False)
        _policy("clip_lesson_comments", "write", "INSERT", COMMENT_INSERT, check=True)
        _policy("clip_lesson_comments", "update", "UPDATE", COMMENT_UPDATE, check=True)
        _policy("clip_lesson_comments", "delete", "DELETE", COMMENT_UPDATE, check=False)


def clip_lesson_table_names() -> tuple[str, ...]:
    """Tables this module installs."""
    return _TABLES
