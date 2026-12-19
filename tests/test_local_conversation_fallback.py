"""Titles for MindMate conversations recovered from local usage rows."""

from services.dify.local_conversation_fallback import conversation_fallback_title


def test_conversation_fallback_title_prefers_stored_title() -> None:
    """A saved title wins over the prompt preview."""
    assert conversation_fallback_title("教研讨论", "你好") == "教研讨论"


def test_conversation_fallback_title_uses_preview_when_untitled() -> None:
    """Untitled rows use the latest prompt preview."""
    assert conversation_fallback_title("  ", "这张图示怎么给学生讲?") == "这张图示怎么给学生讲?"


def test_conversation_fallback_title_empty_when_both_missing() -> None:
    """The library can still show the untitled label."""
    assert conversation_fallback_title(None, None) == ""
