"""MindMate collab shared message history persistence."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from models.domain.mindmate_seminar import MindmateSeminarMessage
from services.features.mindmate_seminar.message_history import (
    normalize_seed_messages,
    page_history_probe,
    persist_seed_messages,
    seminar_user_label,
    serialize_message_row,
)


def test_page_history_probe_keeps_the_newest_window_and_flags_older() -> None:
    """A newest-first probe of cap+1 becomes the latest page, oldest-first."""
    kept, has_more = page_history_probe([5, 4, 3, 2, 1], 4, newest_first=True)
    assert kept == [2, 3, 4, 5]
    assert has_more is True


def test_page_history_probe_reports_a_short_older_page() -> None:
    """An older page shorter than the cap has no further page."""
    kept, has_more = page_history_probe([1], 4, newest_first=True)
    assert kept == [1]
    assert has_more is False


def test_normalize_seed_messages_clamps_user_sender_to_host() -> None:
    """User seed rows always attribute messages to the room host."""
    normalized, error = normalize_seed_messages(
        [{"role": "user", "content": "Hello", "sender_user_id": 999}],
        owner_user_id=42,
    )
    assert error is None
    assert normalized == [{"role": "user", "content": "Hello", "sender_user_id": 42}]


def test_normalize_seed_messages_defaults_user_sender_to_host() -> None:
    """Host thread user rows inherit the host user id when sender is omitted."""
    normalized, error = normalize_seed_messages(
        [{"role": "user", "content": "Hello team"}],
        owner_user_id=42,
    )
    assert error is None
    assert normalized == [{"role": "user", "content": "Hello team", "sender_user_id": 42}]


def test_normalize_seed_messages_rejects_invalid_role() -> None:
    """Only user and assistant roles may be seeded into a room."""
    normalized, error = normalize_seed_messages(
        [{"role": "system", "content": "ignored"}],
        owner_user_id=1,
    )
    assert normalized is None
    assert error == "Invalid seed message role"


@pytest.mark.asyncio
async def test_persist_seed_messages_uses_system_mode() -> None:
    """Copied MindMate lines, including assistant rows, are written in system mode."""
    fake_db = MagicMock()
    fake_db.commit = AsyncMock()
    system_ctx = AsyncMock()
    system_ctx.__aenter__.return_value = fake_db
    system_ctx.__aexit__.return_value = None

    with patch(
        "services.features.mindmate_seminar.message_history.system_rls_session",
        return_value=system_ctx,
    ) as system_rls:
        saved = await persist_seed_messages(
            "session-1",
            [
                {"role": "user", "content": "Hello", "sender_user_id": 42},
                {"role": "assistant", "content": "Hi", "sender_user_id": None},
            ],
        )

    assert saved == 2
    system_rls.assert_called_once_with()
    fake_db.commit.assert_awaited_once()
    rows = [call.args[0] for call in fake_db.add.call_args_list]
    assert [row.role for row in rows] == ["user", "assistant"]
    assert rows[0].sender_user_id == 42
    assert rows[1].sender_user_id is None
    assert rows[0].session_id == "session-1"


def test_seminar_user_label_uses_the_room_name() -> None:
    """MindMate sees the same person the room shows, even when the profile name is blank."""
    named = SimpleNamespace(id=3, name=" 林芳 ", phone="13800000000", email="lin@school.test")
    assert seminar_user_label(named) == "林芳"
    phone_only = SimpleNamespace(id=3, name=" ", phone="13800000000", email="lin@school.test")
    assert seminar_user_label(phone_only) == "13800000000"
    email_only = SimpleNamespace(id=3, name=None, phone=None, email="lin@school.test")
    assert seminar_user_label(email_only) == "lin@school.test"
    id_only = SimpleNamespace(id=3, name=None, phone=None, email=None)
    assert seminar_user_label(id_only) == "3"
    assert seminar_user_label(SimpleNamespace()) is None


def test_serialize_message_row_includes_username_for_user_messages() -> None:
    """History payloads expose a display label for teacher messages."""
    row = MindmateSeminarMessage(
        id=7,
        session_id="session-1",
        role="user",
        content="Question",
        sender_user_id=3,
        created_at=datetime(2026, 7, 5, 12, 0, tzinfo=UTC),
    )
    payload = serialize_message_row(row, "Teacher Li", None, None)
    assert payload["username"] == "Teacher Li"
    assert payload["id"] == 7
