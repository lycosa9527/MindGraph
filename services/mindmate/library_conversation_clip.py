"""Validate MindMate conversation excerpts saved into My library."""

from __future__ import annotations

from typing import Any

MAX_CONVERSATION_CLIPS_PER_USER = 200
MAX_CONVERSATION_CLIP_MESSAGES = 80
MAX_CONVERSATION_CLIP_CHARS = 200_000
MAX_CONVERSATION_CLIP_TITLE = 200
ALLOWED_CLIP_ROLES = frozenset({"user", "assistant"})


def sanitize_conversation_clip_title(title: str) -> str:
    """Return a trimmed title, or MindMate when the title is empty."""
    cleaned = " ".join(title.split())
    if not cleaned:
        return "MindMate"
    return cleaned[:MAX_CONVERSATION_CLIP_TITLE]


def normalize_conversation_clip_messages(raw_messages: list[Any]) -> list[dict[str, str]]:
    """Keep user and assistant turns with non-empty content."""
    if not raw_messages:
        raise ValueError("Conversation excerpt needs at least one message")
    if len(raw_messages) > MAX_CONVERSATION_CLIP_MESSAGES:
        raise ValueError("Conversation excerpt has too many messages")
    cleaned: list[dict[str, str]] = []
    total_chars = 0
    for item in raw_messages:
        if not isinstance(item, dict):
            raise ValueError("Conversation excerpt messages must be objects")
        role = str(item.get("role") or "").strip()
        content = str(item.get("content") or "").strip()
        if role not in ALLOWED_CLIP_ROLES:
            raise ValueError("Conversation excerpt messages must be user or assistant turns")
        if not content:
            continue
        total_chars += len(content)
        if total_chars > MAX_CONVERSATION_CLIP_CHARS:
            raise ValueError("Conversation excerpt is too large")
        cleaned.append({"role": role, "content": content})
    if not cleaned:
        raise ValueError("Conversation excerpt needs at least one message")
    return cleaned
