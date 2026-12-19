"""MindMate folder create requests default to the blue artwork."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from models.requests.requests_mindmate_folders import (
    MindmateFolderCreateRequest,
    MindmateFolderUpdateRequest,
)


def test_mindmate_folder_create_defaults_to_blue() -> None:
    """Omitting style keeps the default blue folder artwork."""
    req = MindmateFolderCreateRequest(name="Notes")
    assert req.style == "blue"


def test_mindmate_folder_create_accepts_design_styles() -> None:
    """Each design-file color is a valid folder style."""
    for style in ("blue", "orange", "green", "purple", "teal"):
        req = MindmateFolderCreateRequest(name="Notes", style=style)
        assert req.style == style


def test_mindmate_folder_create_rejects_unknown_style() -> None:
    """Unknown artwork names are rejected."""
    with pytest.raises(ValidationError):
        MindmateFolderCreateRequest.model_validate({"name": "Notes", "style": "pink"})


def test_mindmate_folder_update_accepts_style_only() -> None:
    """A folder patch may change artwork without renaming."""
    req = MindmateFolderUpdateRequest.model_validate({"style": "teal"})
    assert req.name is None
    assert req.style == "teal"


def test_mindmate_folder_update_requires_name_or_style() -> None:
    """An empty folder patch is rejected."""
    with pytest.raises(ValidationError):
        MindmateFolderUpdateRequest.model_validate({})
