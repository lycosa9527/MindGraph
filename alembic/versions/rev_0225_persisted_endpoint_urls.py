"""Move saved workshop attachment links and demo thumbnails to their new routes.

Revision ID: 0225
Revises: 0224

Attachment storage paths, clip videos and course images use object keys; their
HTTP URLs are generated when read. Only the message bodies and demo documents
below store the application-generated URLs themselves.
"""

import re
from collections.abc import Callable, Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0225"
down_revision: str = "0224"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHAT = ("/api/chat/attachments/", "/api/workshop-chat/attachments/")
_DEMO = ("/api/auth/library-demo/thumbnails/", "/api/auth/demo/thumbnails/")
_DIAGRAM_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
_PAGE_SIZE = 100


def _message_rewriter(source: str, target: str) -> Callable[[str], str]:
    """Match compose Markdown destinations and standalone paths, not external URLs or code."""
    pattern = re.compile(
        r"(?P<code>`+|~{3,})(?s:.*?)(?P=code)"
        rf"|(?:^|(?<=\]\()){re.escape(source)}(?=[0-9]+/download(?:[?#)]|$))",
        re.MULTILINE,
    )

    def rewrite(content: str) -> str:
        return pattern.sub(lambda match: match[0] if match["code"] else target, content)

    return rewrite


def _rewrite_demo(payload: object, source: str, target: str) -> object:
    """Change only thumbnails.<diagram_id>.url when it exactly matches its key."""
    if not isinstance(payload, dict) or not isinstance(payload.get("thumbnails"), dict):
        return payload
    thumbnails = payload["thumbnails"].copy()
    for diagram_id, item in thumbnails.items():
        if _DIAGRAM_ID.fullmatch(diagram_id) and isinstance(item, dict) and item.get("url") == source + diagram_id:
            thumbnails[diagram_id] = {**item, "url": target + diagram_id}
    return {**payload, "thumbnails": thumbnails}


def _rewrite_rows(
    db: sa.Connection,
    table_name: str,
    column: sa.ColumnClause,
    prefix: str,
    rewrite: Callable[[Any], Any],
) -> None:
    """Lock matching rows in bounded pages and leave unchanged rows untouched."""
    table = sa.table(table_name, sa.column("id", sa.Integer()), column)
    row_id = table.c.id
    query = (
        sa.select(row_id, column)
        .where(sa.cast(column, sa.Text()).contains(prefix))
        .order_by(row_id)
        .limit(_PAGE_SIZE)
        .with_for_update()
    )
    update = table.update().where(row_id == sa.bindparam("pk")).values({column: sa.bindparam("value")})
    page = query
    while rows := db.execute(page).all():
        changes = []
        for key, original in rows:
            revised = rewrite(original)
            if revised != original:
                changes.append({"pk": key, "value": revised})
        if changes:
            db.execute(update, changes)
        page = query.where(row_id > rows[-1][0])


def _migrate(chat: tuple[str, str], demo: tuple[str, str]) -> None:
    db = op.get_bind()
    if db.dialect.name == "postgresql":
        db.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))
    rewrite_message = _message_rewriter(*chat)
    for table in ("chat_messages", "direct_messages"):
        _rewrite_rows(db, table, sa.column("content", sa.Text()), chat[0], rewrite_message)
    payload = sa.column("payload", sa.JSON().with_variant(JSONB(), "postgresql"))
    _rewrite_rows(db, "user_library_demos", payload, demo[0], lambda value: _rewrite_demo(value, *demo))


def upgrade() -> None:
    """Switch persisted links to the canonical endpoints."""
    _migrate(_CHAT, _DEMO)


def downgrade() -> None:
    """Restore the URL formats expected by the previous release."""
    _migrate((_CHAT[1], _CHAT[0]), (_DEMO[1], _DEMO[0]))
