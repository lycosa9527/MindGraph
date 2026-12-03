"""A kept minutes card is one JSON object, capped before it is stored."""

from __future__ import annotations

import pytest

from services.features.mindmate_seminar.minutes_store import (
    MAX_MINUTES_DRAFT_CHARS,
    canonical_minutes_draft,
    minutes_draft_body,
)


def test_canonical_minutes_draft_keeps_an_object() -> None:
    """The stored text is the card the client sent."""
    text = canonical_minutes_draft({"consensus": ["先改导入"], "structured": True})
    assert minutes_draft_body(text) == {"consensus": ["先改导入"], "structured": True}


def test_canonical_minutes_draft_rejects_a_blank_card() -> None:
    """An empty object is not a kept card."""
    with pytest.raises(ValueError, match="empty"):
        canonical_minutes_draft({})


def test_canonical_minutes_draft_rejects_an_oversized_card() -> None:
    """The column stores a card, not a transcript."""
    with pytest.raises(ValueError, match="draft_too_large"):
        canonical_minutes_draft({"body": "课" * (MAX_MINUTES_DRAFT_CHARS + 1)})


def test_minutes_draft_body_drops_a_broken_row() -> None:
    """A row that is not JSON reads as no card."""
    assert minutes_draft_body("{") is None
    assert minutes_draft_body("[]") is None
