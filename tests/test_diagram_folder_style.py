"""Diagram folder create requests default to the blue artwork."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from models.requests.requests_diagram import DiagramFolderCreateRequest, DiagramFolderUpdateRequest


def test_diagram_folder_create_defaults_to_blue() -> None:
    """Omitting style keeps the default blue folder artwork."""
    req = DiagramFolderCreateRequest(name="Notes")
    assert req.style == "blue"


def test_diagram_folder_create_accepts_design_styles() -> None:
    """Each design-file color is a valid folder style."""
    for style in ("blue", "orange", "green", "purple", "teal"):
        req = DiagramFolderCreateRequest(name="Notes", style=style)
        assert req.style == style


def test_diagram_folder_create_rejects_unknown_style() -> None:
    """Unknown artwork names are rejected."""
    with pytest.raises(ValidationError):
        DiagramFolderCreateRequest.model_validate({"name": "Notes", "style": "pink"})


def test_diagram_folder_update_accepts_style_only() -> None:
    """A folder patch may change artwork without renaming."""
    req = DiagramFolderUpdateRequest.model_validate({"style": "teal"})
    assert req.name is None
    assert req.style == "teal"


def test_diagram_folder_update_requires_name_or_style() -> None:
    """An empty folder patch is rejected."""
    with pytest.raises(ValidationError):
        DiagramFolderUpdateRequest.model_validate({})
