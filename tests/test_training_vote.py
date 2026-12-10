"""A slide vote keeps both diagrams, and the live counts follow each choice."""

from services.features.training.courses.interact import clean_vote
from services.features.training.courses.repository import _step_payload
from services.features.training.courses.serialize import snapshot_step_payload
from services.features.training.vote_store import count_choices


def test_clean_vote_keeps_two_diagrams() -> None:
    """Both sides survive a save. A missing or unknown side removes the vote."""
    kept = clean_vote(
        {
            "left": {"diagram_type": "bubble_map", "diagram_spec": {"topic": "甲"}},
            "right": {"diagram_type": "mind_map", "diagram_spec": {}},
            "extra": True,
        }
    )
    assert kept == {
        "left": {"diagram_type": "bubble_map", "diagram_spec": {"topic": "甲"}},
        "right": {"diagram_type": "mindmap"},
    }
    assert clean_vote({"left": {"diagram_type": "tree_map"}}) is None
    assert clean_vote({"left": {"diagram_type": "poster"}, "right": {"diagram_type": "tree_map"}}) is None
    assert clean_vote(None) is None


def test_step_payload_and_snapshot_keep_vote() -> None:
    """Autosave and the live class snapshot both carry the two diagrams."""
    payload = _step_payload(
        {
            "type": "canvas",
            "page_key": "canvas",
            "vote": {
                "left": {"diagram_type": "bubble_map", "diagram_spec": {"topic": "左"}},
                "right": {"diagram_type": "tree_map"},
            },
        }
    )
    assert payload["vote"]["left"]["diagram_type"] == "bubble_map"
    assert payload["vote"]["left"]["diagram_spec"] == {"topic": "左"}
    assert payload["vote"]["right"] == {"diagram_type": "tree_map"}
    snapshot = snapshot_step_payload(payload)
    assert snapshot["vote"]["right"]["diagram_type"] == "tree_map"
    assert snapshot_step_payload({"type": "page"}).get("vote") is None


def test_count_choices_tallies_left_and_right() -> None:
    """A later choice replaces the earlier one, so each person is counted once."""
    assert count_choices({"1": "left", "2": "right", "3": "left", "4": "skip"}) == {"left": 2, "right": 1}
    assert count_choices({b"8": b"right"}) == {"left": 0, "right": 1}
    assert count_choices(None) == {"left": 0, "right": 0}
