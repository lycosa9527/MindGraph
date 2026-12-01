"""Validation and sanitization for school consultation form payloads."""

from __future__ import annotations

import re

PHONE_ALLOWED_CHARS = re.compile(r"^[\d\s+\-()]+$")
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
FAKE_MENTION = re.compile(r"<@[^>\s]+>")

NAME_MAX_LEN = 64
PHONE_MAX_LEN = 32
ORG_MAX_LEN = 128
NOTE_MAX_LEN = 500
TOPICS_MAX = 6

# Stable API topic ids (UI labels are i18n).
CONSULT_TOPIC_IDS: frozenset[str] = frozenset(
    {
        "school_private",
        "personal_membership",
        "product_demo",
        "tech_support",
        "partnership",
        "other",
    }
)

# Organization name is required when any of these topics are selected.
ORG_REQUIRED_TOPICS: frozenset[str] = frozenset({"school_private", "partnership"})

CONSULT_TOPIC_LABELS_ZH: dict[str, str] = {
    "school_private": "学校合作",
    "personal_membership": "个人体验使用",
    "product_demo": "培训课程服务",
    "tech_support": "账号与技术支持",
    "partnership": "渠道 / 合作洽谈",
    "other": "其他",
}


def _collapse_whitespace(value: str, *, keep_newlines: bool) -> str:
    if keep_newlines:
        lines = [re.sub(r"[ \t]+", " ", line.strip()) for line in value.splitlines()]
        return "\n".join(line for line in lines if line)
    return re.sub(r"\s+", " ", value.strip())


def sanitize_consult_field(value: str, *, max_len: int, keep_newlines: bool = False) -> str:
    """Normalize user text before WeCom markdown rendering."""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("required")
    cleaned = CONTROL_CHARS.sub("", cleaned)
    cleaned = FAKE_MENTION.sub("", cleaned)
    cleaned = _collapse_whitespace(cleaned, keep_newlines=keep_newlines)
    if not cleaned:
        raise ValueError("required")
    if len(cleaned) > max_len:
        raise ValueError("too_long")
    return cleaned


def validate_consult_phone(value: str) -> str:
    """Accept CN-style mobiles and reasonable landline/international numbers."""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("required")
    if len(cleaned) > PHONE_MAX_LEN:
        raise ValueError("too_long")
    if not PHONE_ALLOWED_CHARS.match(cleaned):
        raise ValueError("invalid_phone")
    digits = re.sub(r"\D", "", cleaned)
    if len(digits) < 7 or len(digits) > 15:
        raise ValueError("invalid_phone")
    return cleaned


def validate_consult_topics(topics: list[str]) -> list[str]:
    """Require at least one known topic id; preserve first-seen order, drop dupes."""
    if not topics:
        raise ValueError("topics_required")
    if len(topics) > TOPICS_MAX:
        raise ValueError("too_many_topics")
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in topics:
        topic = raw.strip()
        if not topic:
            continue
        if topic not in CONSULT_TOPIC_IDS:
            raise ValueError("invalid_topic")
        if topic in seen:
            continue
        seen.add(topic)
        normalized.append(topic)
    if not normalized:
        raise ValueError("topics_required")
    return normalized


def organization_required_for_topics(topics: list[str]) -> bool:
    """True when organization must be non-empty for the selected topics."""
    return bool(ORG_REQUIRED_TOPICS.intersection(topics))


def note_required_for_topics(topics: list[str]) -> bool:
    """True when free-text note must be non-empty (e.g. topic 'other')."""
    return "other" in topics


def format_consult_topics_for_notify(topics: list[str]) -> str:
    """Human-readable topic list for WeCom markdown (zh labels)."""
    labels = [CONSULT_TOPIC_LABELS_ZH.get(topic, topic) for topic in topics]
    return "、".join(labels)
