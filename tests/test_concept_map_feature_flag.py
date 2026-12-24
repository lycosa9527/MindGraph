"""Concept maps stay closed until FEATURE_CONCEPT_MAP is on."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from models import GenerateRequest
from models.common import DiagramType
from routers.api.diagram_generation import _reject_closed_concept_map_generation


def test_new_concept_map_generation_is_blocked_when_flag_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """A new concept-map generate request stays closed while the flag is off."""
    monkeypatch.setattr(
        "routers.api.diagram_generation.config",
        SimpleNamespace(FEATURE_CONCEPT_MAP=False),
    )
    req = GenerateRequest.model_validate({"prompt": "photosynthesis", "diagram_type": DiagramType.CONCEPT_MAP})
    with pytest.raises(HTTPException) as caught:
        _reject_closed_concept_map_generation(req)
    assert caught.value.status_code == 404


def test_open_concept_map_generation_stays_allowed_with_diagram_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Edits on a saved concept map stay allowed while the flag is off."""
    monkeypatch.setattr(
        "routers.api.diagram_generation.config",
        SimpleNamespace(FEATURE_CONCEPT_MAP=False),
    )
    req = GenerateRequest.model_validate(
        {
            "prompt": "photosynthesis",
            "diagram_type": DiagramType.CONCEPT_MAP,
            "diagram_id": "saved-map",
        }
    )
    _reject_closed_concept_map_generation(req)


def test_concept_map_generation_opens_when_flag_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """Turning the flag on allows a new concept-map generate request."""
    monkeypatch.setattr(
        "routers.api.diagram_generation.config",
        SimpleNamespace(FEATURE_CONCEPT_MAP=True),
    )
    req = GenerateRequest.model_validate({"prompt": "photosynthesis", "diagram_type": DiagramType.CONCEPT_MAP})
    _reject_closed_concept_map_generation(req)
