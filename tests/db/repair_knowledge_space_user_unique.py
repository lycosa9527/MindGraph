"""Exercise revision 0196 against the throwaway cluster inside test_fresh_migrations."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.orm import Session

from models.domain.auth import User
from models.domain.knowledge_space import KnowledgeDocument, KnowledgeSpace

_MIGRATION = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "rev_0196_knowledge_space_user_unique.py"
_SPEC = importlib.util.spec_from_file_location("rev_0196_knowledge_space_user_unique", _MIGRATION)
if _SPEC is None or _SPEC.loader is None:
    raise RuntimeError(f"Cannot load {_MIGRATION}")
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)

_COUNT_SPACES = sa.text("SELECT count(*) FROM knowledge_spaces WHERE user_id = :user_id")
_FILE_NAMES = sa.text(
    "SELECT doc.file_name FROM knowledge_documents AS doc "
    "JOIN knowledge_spaces AS space ON space.id = doc.space_id "
    "WHERE space.user_id = :user_id"
)
_CONFLICT_INSERT = sa.text(
    "INSERT INTO knowledge_spaces (user_id, created_at, updated_at) "
    "VALUES (:user_id, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP) "
    "ON CONFLICT (user_id) DO NOTHING"
)


def exercise_missing_knowledge_space_user_unique(connection: sa.Connection) -> None:
    """A database with only the non-unique user index must accept ON CONFLICT after repair."""
    assert _MODULE.has_usable_knowledge_space_user_unique(connection)
    nested = connection.begin_nested()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        _MODULE.drop_knowledge_space_user_uniques(connection, only_unusable=False)
        assert not _MODULE.has_usable_knowledge_space_user_unique(connection)
        user_id = _seed_duplicate_spaces(session)
        session.expunge_all()
        _MODULE.ensure_knowledge_space_user_unique(connection)
        _assert_repaired(connection, user_id)
    finally:
        session.close()
        nested.rollback()


def _seed_duplicate_spaces(session: Session) -> int:
    """Two spaces and the same file name, which the missing constraint would allow."""
    user = User(phone="space-repair", password_hash="x")
    session.add(user)
    session.flush()
    kept = KnowledgeSpace(user_id=user.id)
    dropped = KnowledgeSpace(user_id=user.id)
    session.add_all([kept, dropped])
    session.flush()
    session.add_all(
        [
            _document(kept.id, "kept"),
            _document(dropped.id, "dropped"),
        ]
    )
    session.flush()
    return user.id


def _document(space_id: int, file_path: str) -> KnowledgeDocument:
    return KnowledgeDocument(
        space_id=space_id,
        file_name="notes.txt",
        file_path=file_path,
        file_type="text/plain",
        file_size=1,
        status="pending",
    )


def _assert_repaired(connection: sa.Connection, user_id: int) -> None:
    """One space remains, both files survive, and a repeat insert does not raise."""
    assert _MODULE.has_usable_knowledge_space_user_unique(connection)
    params = {"user_id": user_id}
    assert connection.execute(_COUNT_SPACES, params).scalar_one() == 1
    names = connection.execute(_FILE_NAMES, params).scalars().all()
    assert len(names) == 2
    assert "notes.txt" in names
    renamed = next(name for name in names if name != "notes.txt")
    assert renamed.startswith("merged-")
    assert renamed.endswith("-notes.txt")
    connection.execute(_CONFLICT_INSERT, params)
    assert connection.execute(_COUNT_SPACES, params).scalar_one() == 1
