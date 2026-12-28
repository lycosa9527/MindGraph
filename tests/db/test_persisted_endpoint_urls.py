"""Exercise the endpoint cutover on in-memory rows, without the application or a server."""

import json
import runpy
from collections.abc import Iterator
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

_FILE = Path(__file__).resolve().parents[2] / "alembic/versions/rev_0225_persisted_endpoint_urls.py"
_REVISION = runpy.run_path(str(_FILE))
_OLD_FILE = "/api/chat/attachments/42/download"
_NEW_FILE = "/api/workshop-chat/attachments/42/download"
_OLD_THUMB = "/api/auth/library-demo/thumbnails/"
_NEW_THUMB = "/api/auth/demo/thumbnails/"


@pytest.fixture(name="db")
def _database() -> Iterator[sa.Connection]:
    """Provide only the persisted fields the migration needs."""
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn, Operations.context(MigrationContext.configure(conn)):
        for table in ("chat_messages", "direct_messages"):
            conn.exec_driver_sql(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY, content TEXT, edited_at TEXT)")
        conn.exec_driver_sql("CREATE TABLE user_library_demos (id INTEGER PRIMARY KEY, payload JSON, updated_at TEXT)")
        yield conn
    engine.dispose()


@pytest.mark.parametrize("table", ["chat_messages", "direct_messages"])
def test_workshop_links(db: sa.Connection, table: str) -> None:
    """Rewrite every local file/image link while leaving third-party URLs and examples alone."""
    assert (_REVISION["revision"], _REVISION["down_revision"]) == ("0225", "0224")
    untouched = (
        f"[foreign](https://other.test{_OLD_FILE})\n"
        f"[cdn](//other.test{_OLD_FILE})\n"
        f"[query](https://other.test/?return={_OLD_FILE})\n"
        f"Example: {_OLD_FILE} [subpath]({_OLD_FILE}/archive) [suffix]({_OLD_FILE}ed)\n"
        f"`![inline]({_OLD_FILE})`\n```\n[code]({_OLD_FILE})\n```\n"
        "[bad](/api/chat/attachments/not-an-id/download) [other](/api/chat/channels)"
    )
    original = (
        f"备课 ![mg:abc]({_OLD_FILE}) [notes.pdf]({_OLD_FILE}?v=2#page=1)\n"
        "<!-- mg-diagram-id:abc -->\n/api/chat/attachments/87/download\n"
    )
    db.exec_driver_sql(
        f"INSERT INTO {table} VALUES (?, ?, 'original')",
        [(1, untouched), (2, original + untouched)],
    )
    read = sa.text(f"SELECT content, edited_at FROM {table} ORDER BY id")
    _REVISION["upgrade"]()
    expected = original.replace("/api/chat/", "/api/workshop-chat/")
    assert db.execute(read).all() == [(untouched, "original"), (expected + untouched, "original")]
    _REVISION["upgrade"]()
    assert db.scalar(sa.text("SELECT total_changes()")) == 3
    _REVISION["downgrade"]()
    assert db.execute(read).all() == [(untouched, "original"), (original + untouched, "original")]


def test_unchanged_candidates_do_not_block_later_pages(db: sa.Connection) -> None:
    """Advance past pages of non-matching URLs without skipping or rewriting newer links."""
    existing = f"[new]({_NEW_FILE})"
    rows = [(key, f"https://example.test{_OLD_FILE}") for key in range(1, 205)]
    rows.append((300, f"{existing} [old]({_OLD_FILE})"))
    db.exec_driver_sql("INSERT INTO chat_messages (id, content) VALUES (?, ?)", rows)
    _REVISION["upgrade"]()
    assert db.scalar(sa.text("SELECT content FROM chat_messages WHERE id = 300")) == f"{existing} [old]({_NEW_FILE})"
    assert db.scalar(sa.text("SELECT total_changes()")) == len(rows) + 1


def test_demo_thumbnail_urls(db: sa.Connection) -> None:
    """Keep user captions, malformed entries, empty stamps and mismatched diagram IDs intact."""
    old = _OLD_THUMB + "slide-1"
    untouched = {
        "other": {"url": old},
        "remote": {"url": f"https://example.test{_OLD_THUMB}remote"},
        "bad/path": {"url": _OLD_THUMB + "bad/path"},
        "empty": {"url": "", "updatedAt": "2026-09-30"},
        "broken": old,
    }
    metadata = {"updatedAt": "2026-09-30T00:00:00Z", "alt": old}
    payload = {
        "captions": {"slide-1": {"text": old, "html": f"<p>{old}</p>"}},
        "lists": [{"name": old}],
        "thumbnails": {**untouched, "slide-1": {**metadata, "url": old}},
    }
    malformed = {"thumbnails": [{"url": old}]}
    db.exec_driver_sql(
        "INSERT INTO user_library_demos VALUES (?, ?, 'original')",
        [(1, json.dumps(payload)), (2, json.dumps(malformed))],
    )
    read = sa.text("SELECT payload, updated_at FROM user_library_demos ORDER BY id").columns(payload=sa.JSON())
    _REVISION["upgrade"]()
    migrated = {**untouched, "slide-1": {**metadata, "url": _NEW_THUMB + "slide-1"}}
    assert db.execute(read).all() == [({**payload, "thumbnails": migrated}, "original"), (malformed, "original")]
    _REVISION["upgrade"]()
    assert db.scalar(sa.text("SELECT total_changes()")) == 3
    _REVISION["downgrade"]()
    assert db.execute(read).all() == [(payload, "original"), (malformed, "original")]
