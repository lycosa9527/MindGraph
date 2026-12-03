"""Prev/next walks the guided-reading order, then course slides."""

from routers.api.training_play_routes import _step_extras
from services.features.training.payloads import command_etag, snapshot_from_session
from services.features.training.play_advance import resolve_play_cursor


def test_resolve_play_cursor_ignores_legacy_mark_steps() -> None:
    """A course saved with several mark steps still moves one slide per click."""
    steps = [
        {"mark_step": 1, "mark_steps": 3, "overlays": [{"step": 2}, {"step": 3}]},
        {"mark_step": 1, "mark_steps": 1, "overlays": []},
    ]
    assert resolve_play_cursor(steps, 0, steps[0], 1) == (1, None)
    assert resolve_play_cursor(steps, 1, steps[1], -1) == (0, None)
    assert resolve_play_cursor(steps, 1, steps[1], 1) == (1, None)


def test_resolve_play_cursor_walks_a_saved_order_before_the_next_slide() -> None:
    """A committed node list is the slide's play sequence."""
    slide = {
        "interact": {
            "mode": "read",
            "sequence_saved": True,
            "read_order": ["a", "b", "c"],
            "play_index": 0,
        },
    }
    steps = [slide, {}]
    assert resolve_play_cursor(steps, 0, slide, 1) == (0, 1)
    slide["interact"]["play_index"] = 2
    assert resolve_play_cursor(steps, 0, slide, 1) == (1, 0)
    assert resolve_play_cursor(steps, 1, steps[1], -1) == (0, 2)


def test_resolve_play_cursor_finishes_the_order_then_the_strip() -> None:
    """A slide keeps the teacher until the order list is done, then the filmstrip continues."""
    slide = {
        "interact": {
            "mode": "read",
            "sequence_saved": True,
            "read_order": ["a", "b"],
            "play_index": 0,
        },
    }
    steps = [slide, {}, {}]
    assert resolve_play_cursor(steps, 0, slide, 1) == (0, 1)
    slide["interact"]["play_index"] = 1
    assert resolve_play_cursor(steps, 0, slide, 1) == (1, 0)
    assert resolve_play_cursor(steps, 1, steps[1], 1) == (2, None)


def test_command_etag_is_per_session() -> None:
    """Restarts at seq 1 must not share the previous session ETag."""
    assert command_etag("sess-1", 4, "live") == '"sess-1:4:live"'
    assert command_etag(None, 0) == '"none:0:none"'


def test_step_extras_reenable_pull_after_free() -> None:
    """Next / play always pull teachers back, even if the slide was authored free."""
    extras = _step_extras(
        "course-1",
        0,
        {"type": "page", "page_key": "auth", "pull_users": False},
    )
    assert extras["pull_users"] is True
    assert extras["diagram_type"] is None


def test_snapshot_exposes_free_release() -> None:
    """Session-level pull_users false is visible to clients."""
    body = snapshot_from_session(
        {
            "state": "live",
            "session_id": "s",
            "org_id": 1,
            "seq": 2,
            "instructor_id": 9,
            "pull_users": False,
            "step_count": 4,
        }
    )
    assert body["pull_users"] is False
    assert body["step_count"] == 4
