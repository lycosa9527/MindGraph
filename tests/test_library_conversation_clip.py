"""Conversation-excerpt validation for My library."""

from services.mindmate.library_conversation_clip import (
    MAX_CONVERSATION_CLIP_MESSAGES,
    normalize_conversation_clip_messages,
    sanitize_conversation_clip_title,
)


def test_sanitize_conversation_clip_title_falls_back() -> None:
    """Empty titles become MindMate and long titles are trimmed."""
    assert sanitize_conversation_clip_title("  ") == "MindMate"
    assert sanitize_conversation_clip_title("  光合作用   笔记 ") == "光合作用 笔记"
    assert len(sanitize_conversation_clip_title("a" * 240)) == 200


def test_normalize_conversation_clip_messages_keeps_turns() -> None:
    """User and assistant turns with text are stored in order."""
    messages = normalize_conversation_clip_messages(
        [
            {"role": "user", "content": " 什么是光合作用？ "},
            {"role": "assistant", "content": "植物把光能变成化学能。"},
            {"role": "assistant", "content": "   "},
        ]
    )
    assert messages == [
        {"role": "user", "content": "什么是光合作用？"},
        {"role": "assistant", "content": "植物把光能变成化学能。"},
    ]


def test_normalize_conversation_clip_messages_rejects_bad_payloads() -> None:
    """Empty, oversized, or unknown-role excerpts are rejected."""
    try:
        normalize_conversation_clip_messages([])
        raise AssertionError("empty excerpt should fail")
    except ValueError:
        pass
    try:
        normalize_conversation_clip_messages([{"role": "system", "content": "nope"}])
        raise AssertionError("system role should fail")
    except ValueError:
        pass
    too_many = [{"role": "user", "content": "问"}] * (MAX_CONVERSATION_CLIP_MESSAGES + 1)
    try:
        normalize_conversation_clip_messages(too_many)
        raise AssertionError("too many messages should fail")
    except ValueError:
        pass
