"""Slide look: hidden slides and page backgrounds."""

from __future__ import annotations

import pytest

from services.features.training.courses.slide_style import (
    background_with_url,
    clean_slide_background,
    optional_hidden,
    snapshot_background,
)

PICTURE_ID = "0b6c3c39-3d8f-4a65-9a7f-8d7c50b0f1a2"


def test_optional_hidden_needs_a_real_true() -> None:
    """Only an explicit True hides a slide."""
    assert optional_hidden(True) is True
    assert optional_hidden("yes") is False
    assert optional_hidden(1) is False
    assert optional_hidden(None) is False


def test_clean_slide_background_keeps_hex_colour_and_picture() -> None:
    """Hex colours are lower-cased; anything else is dropped; empty means white."""
    assert clean_slide_background(None) is None
    assert clean_slide_background({"color": "red"}) is None
    assert clean_slide_background({"color": "#FFAA00"}) == {"color": "#ffaa00"}
    assert clean_slide_background({"color": "#ffaa00", "asset_id": PICTURE_ID}) == {
        "color": "#ffaa00",
        "asset_id": PICTURE_ID,
    }


def test_clean_slide_background_rejects_a_bad_picture_id() -> None:
    """A malformed asset id is an error, like other step asset ids."""
    with pytest.raises(ValueError):
        clean_slide_background({"asset_id": "not-a-uuid"})


def test_background_with_url_fills_the_picture_url() -> None:
    """A picture without a stored file is dropped; the colour stays."""
    urls = {PICTURE_ID: "/api/training/assets/bg.png"}
    assert background_with_url(
        {"color": "#123456", "asset_id": PICTURE_ID},
        urls.get,
    ) == {"color": "#123456", "asset_id": PICTURE_ID, "image_url": "/api/training/assets/bg.png"}
    assert background_with_url(
        {"color": "#123456", "asset_id": "0b6c3c39-0000-4a65-9a7f-8d7c50b0f1a2"},
        urls.get,
    ) == {"color": "#123456"}
    assert background_with_url("blue", urls.get) is None


def test_snapshot_background_keeps_colour_and_url_only() -> None:
    """The live session gets what the screen needs, not the asset id."""
    assert snapshot_background({"color": "#123456", "asset_id": PICTURE_ID, "image_url": "/a.png"}) == {
        "color": "#123456",
        "image_url": "/a.png",
    }
    assert snapshot_background({}) is None
