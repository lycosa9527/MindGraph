"""Slide interaction payload stays on the course step and drops unknown modes."""

import pytest

from services.features.training.courses.diagram_spec import clean_diagram_spec
from services.features.training.courses.interact import clean_interact
from services.features.training.courses.repository import _step_payload
from services.features.training.courses.serialize import snapshot_step_payload


def test_clean_interact_keeps_drag_and_drops_other_modes() -> None:
    """Drag-to-build survives cleaning. Retired guided reading and quiz modes are removed."""
    drag = clean_interact(
        {
            "mode": "drag",
            "blanks": [{"node_id": "n1", "answer": "根", "hint": "想想根的位置"}, {"answer": "x"}],
            "sequence_saved": True,
            "read_order": ["n1"],
            "node_extras": [{"node_id": "n1", "kinds": ["video"], "vod_media_id": "vid-1"}],
        }
    )
    assert drag == {
        "mode": "drag",
        "blanks": [{"node_id": "n1", "answer": "根", "hint": "想想根的位置"}],
        "sequence_saved": True,
    }
    assert clean_interact({"mode": "drag"}) == {"mode": "drag", "blanks": [], "sequence_saved": False}
    assert clean_interact({"mode": "read", "read_order": ["a"], "sequence_saved": True}) is None
    assert clean_interact({"mode": "quiz", "quizzes": [{"node_id": "n1"}]}) is None
    assert clean_interact({"mode": "dance"}) is None
    assert clean_interact(None) is None


def test_step_payload_and_snapshot_keep_interact() -> None:
    """Autosave and the live snapshot both carry the interaction block."""
    payload = _step_payload(
        {
            "type": "canvas",
            "page_key": "canvas",
            "interact": {"mode": "drag", "blanks": [{"node_id": "a", "answer": "根"}]},
        }
    )
    assert payload["interact"]["mode"] == "drag"
    assert payload["interact"]["blanks"] == [{"node_id": "a", "answer": "根"}]
    snapshot = snapshot_step_payload({"type": "canvas", "interact": payload["interact"]})
    assert snapshot["interact"]["mode"] == "drag"
    assert snapshot_step_payload({"type": "page"}).get("interact") is None
    legacy = _step_payload({"type": "canvas", "page_key": "canvas", "interact": {"mode": "read"}})
    assert legacy["interact"] is None


def test_step_payload_keeps_glasses_cue() -> None:
    """The spoken line and reveal mode survive save and the play snapshot."""
    payload = _step_payload(
        {
            "type": "slide",
            "glasses_line": " Welcome to MindGlass demo, please tap to continue. ",
            "glasses_reveal": "clockwise",
        }
    )
    assert payload["glasses_line"] == "Welcome to MindGlass demo, please tap to continue."
    assert payload["glasses_reveal"] == "clockwise"
    assert payload["glasses_qr"] is False
    assert payload["glasses_pace"] == 280
    assert payload["glasses_rate"] == 1.0
    marked = _step_payload({"type": "slide", "glasses_qr": True, "glasses_pace": 40, "glasses_rate": 3})
    assert marked["glasses_qr"] is True
    assert marked["glasses_pace"] == 160
    assert marked["glasses_rate"] == 1.6
    assert _step_payload({"type": "slide", "glasses_qr": "false"})["glasses_qr"] is False
    assert _step_payload({"type": "slide", "glasses_reveal": "spin"})["glasses_reveal"] == ""
    snapshot = snapshot_step_payload(payload)
    assert snapshot["glasses_line"].startswith("Welcome")
    assert snapshot["glasses_reveal"] == "clockwise"
    with pytest.raises(ValueError, match="glasses_line"):
        _step_payload({"type": "slide", "glasses_line": "x" * 401})


def test_step_payload_keeps_anim_advance() -> None:
    """Click-to-next survives save. Anything else plays the animations through."""
    stored = _step_payload({"type": "slide", "anim_advance": "click"})
    assert stored["anim_advance"] == "click"
    assert _step_payload({"type": "slide", "anim_advance": "auto"})["anim_advance"] == ""
    assert snapshot_step_payload(stored)["anim_advance"] == "click"


def test_step_payload_keeps_full_canvas() -> None:
    """A full-canvas slide stays full after save and when the class snapshot is built."""
    stored = _step_payload({"type": "canvas", "page_key": "canvas", "full_canvas": True})
    assert stored["full_canvas"] is True
    assert _step_payload({"type": "canvas", "page_key": "canvas"})["full_canvas"] is False
    assert snapshot_step_payload(stored)["full_canvas"] is True


def test_step_payload_keeps_diagram_spec() -> None:
    """Canvas nodes stay on the course so drag-practice blank ids survive reload."""
    spec = {"type": "mindmap", "topic": "AI", "nodes": [{"id": "topic", "text": "AI"}]}
    payload = _step_payload(
        {
            "type": "canvas",
            "page_key": "canvas",
            "diagram_spec": spec,
            "interact": {"mode": "drag", "blanks": [{"node_id": "topic", "answer": "AI"}]},
        }
    )
    assert payload["diagram_spec"]["topic"] == "AI"
    assert payload["diagram_spec"]["nodes"][0]["id"] == "topic"
    assert "llm_results" not in (clean_diagram_spec({**spec, "llm_results": {"x": 1}}) or {})
    snapshot = snapshot_step_payload({"type": "canvas", "diagram_spec": payload["diagram_spec"]})
    assert snapshot["diagram_spec"]["topic"] == "AI"
    assert clean_diagram_spec(None) is None
    assert clean_diagram_spec([]) is None


def test_step_payload_keeps_slide_transition() -> None:
    """Each slide keeps its entrance, and an unknown effect is dropped."""
    payload = _step_payload(
        {
            "type": "page",
            "page_key": "mindgraph",
            "transition": {"effect": "wipe", "direction": "up", "duration": 800},
        }
    )
    assert payload["transition"] == {"effect": "wipe", "direction": "up", "duration": 800}
    assert _step_payload({"type": "page", "transition": {"effect": "fly"}})["transition"] is None
    snapshot = snapshot_step_payload({"type": "page", "transition": payload["transition"]})
    assert snapshot["transition"]["effect"] == "wipe"


def test_step_payload_keeps_interact_diagram() -> None:
    """The class exercise remembers a known diagram and drops anything else."""
    payload = _step_payload({"type": "page", "interact_diagram": "tree_map"})
    assert payload["interact_diagram"] == "tree_map"
    assert snapshot_step_payload(payload)["interact_diagram"] == "tree_map"
    assert _step_payload({"type": "page", "interact_diagram": "mind_map"})["interact_diagram"] == "mindmap"
    assert _step_payload({"type": "page", "interact_diagram": "poster"})["interact_diagram"] is None
