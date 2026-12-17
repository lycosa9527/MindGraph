"""Course step sanitizers, serializers and snapshots."""

from __future__ import annotations


import pytest

from models.domain.training import TrainingCourseAsset
from services.features.training.courses.constants import (
    DOUBLE_BUBBLE_COURSE_ID,
    FOCUS_KEYS,
    MODAL_KEYS,
    STEP_TYPES,
    clean_diagram_box,
    clean_node_anims,
    clean_overlay_anim,
    tidy_overlay,
    clean_subtitle,
    normalize_mindmap_canvas_mode,
    optional_notes,
    optional_slide_layout,
    optional_step_key,
)
from services.features.training.courses.cover_png import build_double_bubble_cover_png
from services.features.training.courses.repository import _stable_step_id
from services.features.training.courses.serialize import (
    localized_text,
    snapshot_step_payload,
    step_navigation_fields,
    step_preview_url,
)
from services.features.training.payloads import snapshot_from_session
from services.features.training.storage.keys import course_id_from_key


def test_snapshot_includes_course_fields() -> None:
    """Command snapshot exposes course_id and step."""
    empty = snapshot_from_session(None)
    assert empty["course_id"] is None
    assert empty["step"] is None
    filled = snapshot_from_session(
        {
            "state": "live",
            "session_id": "s",
            "org_id": 1,
            "seq": 2,
            "course_id": DOUBLE_BUBBLE_COURSE_ID,
            "step_index": 0,
            "step": {"type": "canvas"},
        }
    )
    assert filled["course_id"] == DOUBLE_BUBBLE_COURSE_ID
    assert filled["step"]["type"] == "canvas"


def test_snapshot_hides_notes_from_teachers() -> None:
    """Speaker notes stay on the instructor command payload only."""
    session = {
        "state": "live",
        "session_id": "s",
        "org_id": 1,
        "seq": 2,
        "instructor_id": 9,
        "course_id": DOUBLE_BUBBLE_COURSE_ID,
        "step_index": 0,
        "step": {"type": "page", "notes": "先点注册"},
    }
    teacher = snapshot_from_session(session, viewer_user_id=3)
    instructor = snapshot_from_session(session, viewer_user_id=9)
    assert "notes" not in teacher["step"]
    assert instructor["step"]["notes"] == "先点注册"


def test_snapshot_uses_instructor_notes_field() -> None:
    """Redis keeps notes off the step blob; instructors still see them."""
    session = {
        "state": "live",
        "session_id": "s",
        "org_id": 1,
        "seq": 2,
        "instructor_id": 9,
        "course_id": DOUBLE_BUBBLE_COURSE_ID,
        "step_index": 0,
        "step": {"type": "page"},
        "instructor_notes": "讲义",
    }
    teacher = snapshot_from_session(session, viewer_user_id=3)
    instructor = snapshot_from_session(session, viewer_user_id=9)
    assert "notes" not in teacher["step"]
    assert instructor["step"]["notes"] == "讲义"


def test_stable_step_id_reuses_client_uuid() -> None:
    """Autosave keeps the author's step id when it is a UUID."""
    kept = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
    assert _stable_step_id({"id": kept}, set()) == kept
    assert _stable_step_id({"id": kept}, {kept}) != kept
    assert snapshot_step_payload({"type": "page", "notes": "secret"}).get("notes") is None


def test_localized_text_and_cover_png() -> None:
    """Bilingual fields and the seed cover PNG are well-formed."""
    assert localized_text({"zh": "甲", "en": "A"}, "zh") == "甲"
    assert localized_text({"zh": "甲", "en": "A"}, "en") == "A"
    png = build_double_bubble_cover_png()
    assert png.startswith(b"\x89PNG")
    step = snapshot_step_payload(
        {
            "type": "page",
            "page_key": "mindgraph",
            "pull_users": True,
            "asset_url": "/api/training/assets/courses/x/slides/a.png",
            "overlays": [],
            "modal_key": "language-settings",
            "focus_key": "mindmap-v2",
            "notes": "点击思维导图",
        }
    )
    assert step["asset_url"].startswith("/api/training/assets/")
    assert step["page_key"] == "mindgraph"
    assert step["pull_users"] is True
    assert step["modal_key"] == "language-settings"
    assert step["focus_key"] == "mindmap-v2"
    assert "notes" not in step
    assert "mark_step" not in step
    assert not step["node_anims"]


def test_tidy_overlay_keeps_entrance_fill_and_shadow() -> None:
    """A text box keeps its animation, solid fill, and explicit shadow."""
    row = {
        "kind": "text",
        "id": "mtext",
        "fill": "#AABBCC",
        "shadow": False,
        "anim": {"effect": "fadeOut", "duration": 800, "order": 2, "start": "click", "junk": 1},
        "src": "https://example.invalid/gone.png",
    }
    tidy_overlay(row)
    assert row["fill"] == "#aabbcc"
    assert row["shadow"] is False
    assert row["anim"] == {
        "effect": "fadeOut",
        "duration": 800,
        "order": 2,
        "start": "click",
    }
    assert clean_overlay_anim({"effect": "nope"}) is None
    empty = {"kind": "text", "anim": None, "fill": "red", "shadow": "yes"}
    tidy_overlay(empty)
    assert "anim" not in empty
    assert "fill" not in empty
    assert "shadow" not in empty


def test_clean_node_anims_keeps_one_valid_entry_per_node() -> None:
    """Unknown effects and repeat nodes drop; duration and order clamp."""
    cleaned = clean_node_anims(
        [
            {"node": "n1", "effect": "zoom", "duration": 50, "order": 2},
            {"node": "n1", "effect": "fade", "duration": 500, "order": 3},
            {"node": "n2", "effect": "spin", "duration": 500, "order": 1},
            {"node": "", "effect": "fade"},
            "junk",
        ]
    )
    assert cleaned == [{"node": "n1", "effect": "zoom", "duration": 200, "order": 2}]
    assert not clean_node_anims(None)


def test_clean_node_anims_keeps_voice_sync() -> None:
    """A synced entrance keeps its start time and phrase; half a pair is dropped."""
    cleaned = clean_node_anims(
        [
            {"node": "n1", "effect": "fade", "duration": 500, "order": 0, "at": 1250.7, "cue": 2},
            {"node": "n2", "effect": "fade", "duration": 500, "order": 1, "at": 900},
        ]
    )
    assert cleaned[0]["at"] == 1250
    assert cleaned[0]["cue"] == 2
    assert "at" not in cleaned[1]


def test_clean_node_anims_keeps_a_canvas_control() -> None:
    """A toolbar control keeps its name and may wait for a click."""
    cleaned = clean_node_anims(
        [
            {
                "node": "chrome:mindmap-ribbon-tab-file",
                "effect": "zoom",
                "duration": 500,
                "order": 0,
                "start": "click",
                "label": "文件",
            }
        ]
    )
    assert cleaned == [
        {
            "node": "chrome:mindmap-ribbon-tab-file",
            "effect": "zoom",
            "duration": 500,
            "order": 0,
            "start": "click",
            "label": "文件",
        }
    ]


def test_clean_node_anims_keeps_with_previous_only() -> None:
    """A node may start with the one before; an on-click start falls back to after."""
    cleaned = clean_node_anims(
        [
            {"node": "n1", "effect": "fade", "duration": 500, "order": 0, "start": "with"},
            {"node": "n2", "effect": "fade", "duration": 500, "order": 1, "start": "click"},
        ]
    )
    assert cleaned[0]["start"] == "with"
    assert "start" not in cleaned[1]


def test_optional_slide_layout_keeps_known_layouts_only() -> None:
    """Full-page and unknown layouts store as None."""
    assert optional_slide_layout("title-slide") == "title-slide"
    assert optional_slide_layout(" title ") == "title"
    assert optional_slide_layout("side") == "side"
    assert optional_slide_layout("diagram") is None
    assert optional_slide_layout("poster") is None
    assert optional_slide_layout(None) is None


def test_clean_subtitle_falls_back_to_default_look() -> None:
    """Missing style stays None; bad choices fall back; only a real False hides it."""
    assert clean_subtitle(None) is None
    assert clean_subtitle({"show": False, "position": "top", "size": "lg", "look": "card"}) == {
        "show": False,
        "position": "top",
        "size": "lg",
        "look": "card",
        "color": "#1c1917",
    }
    assert clean_subtitle({"show": 0, "position": "left", "size": "xl", "look": "neon", "color": "#AABBCC"}) == {
        "show": True,
        "position": "bottom",
        "size": "md",
        "look": "band",
        "color": "#aabbcc",
    }


def test_clean_diagram_box_stays_on_the_page() -> None:
    """Spans clamp to the minimum and the page; the center pulls the box back on."""
    assert clean_diagram_box(None) is None
    assert clean_diagram_box({"x": 98, "y": "10", "w": 40, "h": 4}) == {
        "x": 80.0,
        "y": 10.0,
        "w": 40.0,
        "h": 12.0,
    }
    assert clean_diagram_box({"x": True, "y": "nan", "w": "wide", "h": 300}) == {
        "x": 50.0,
        "y": 50.0,
        "w": 100.0,
        "h": 100.0,
    }


def test_page_step_type_is_allowed() -> None:
    """Auth and other app pages persist as step type page."""
    assert "page" in STEP_TYPES


def test_optional_step_key_allowlist() -> None:
    """Page follow targets accept only the closed modal/button catalog."""
    assert optional_step_key("", MODAL_KEYS, "modal_key") is None
    assert optional_step_key("language-settings", MODAL_KEYS, "modal_key") == "language-settings"
    assert optional_step_key("diagram-mindmap", FOCUS_KEYS, "focus_key") == "diagram-mindmap"
    assert optional_step_key("auth-register", FOCUS_KEYS, "focus_key") == "auth-register"
    with pytest.raises(ValueError, match="modal_key"):
        optional_step_key("not-a-modal", MODAL_KEYS, "modal_key")
    with pytest.raises(ValueError, match="focus_key"):
        optional_step_key("window.alert", FOCUS_KEYS, "focus_key")
    assert optional_notes("  讲到这里  ") == "讲到这里"
    with pytest.raises(ValueError, match="notes"):
        optional_notes("x" * 4001)
    assert normalize_mindmap_canvas_mode(None) is None
    assert normalize_mindmap_canvas_mode("v3") == "v2"
    assert normalize_mindmap_canvas_mode("legacy") == "v2"
    with pytest.raises(ValueError, match="mindmap_canvas_mode"):
        normalize_mindmap_canvas_mode("v4")


def test_slide_preview_falls_back_to_the_uploaded_file() -> None:
    """PPT slides use the uploaded file as the filmstrip preview."""
    slide = TrainingCourseAsset(
        id="slide-preview",
        course_id=DOUBLE_BUBBLE_COURSE_ID,
        role="slide",
        logical_key=f"courses/{DOUBLE_BUBBLE_COURSE_ID}/slides/a.png",
        mime="image/png",
        bytes_size=1,
    )
    assert step_preview_url("slide", slide, None) == (
        f"/api/training/assets/courses/{DOUBLE_BUBBLE_COURSE_ID}/slides/a.png"
    )
    thumb = TrainingCourseAsset(
        id="thumb-preview",
        course_id=DOUBLE_BUBBLE_COURSE_ID,
        role="thumb",
        logical_key=f"courses/{DOUBLE_BUBBLE_COURSE_ID}/thumbs/b.png",
        mime="image/png",
        bytes_size=1,
    )
    assert step_preview_url("page", None, thumb) == (
        f"/api/training/assets/courses/{DOUBLE_BUBBLE_COURSE_ID}/thumbs/b.png"
    )


def test_serialize_step_defaults_canvas_pull() -> None:
    """Legacy canvas steps pull teachers to the canvas page."""
    page_key, pull_users = step_navigation_fields("canvas", {"diagram_type": "double_bubble_map", "topic_options": []})
    assert page_key == "canvas"
    assert pull_users is True


def test_grant_cannot_target_another_folder() -> None:
    """A key from another course UUID does not belong to the seed course."""
    other = "11111111-1111-4111-8111-111111111111"
    key = f"courses/{other}/cover.png"
    assert course_id_from_key(key) != DOUBLE_BUBBLE_COURSE_ID
