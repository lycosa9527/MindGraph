"""Training course constants and seed identifiers."""

from __future__ import annotations

import math
import re
from typing import Any

STEP_TYPES = frozenset({"canvas", "slide", "video", "page"})
# Archived page keys stay valid so stored courses that named removed modules still load.
PAGE_KEYS = frozenset(
    {
        "auth",
        "mindgraph",
        "canvas",
        "mindmate",
        "askonce",
        "maite",
        "debateverse",
        "zhihui",
        "library",
        "template",
        "course",
        "knowledge",
        "showcase",
        "community",
        "voice-notes",
        "thinking-coins",
    }
)
MODAL_KEYS = frozenset(
    {
        "language-settings",
        "account",
        "thinking-coins",
        "product-roadmap",
        "update-log",
        "october-update",
        "login",
        "online-collab",
        "export-community",
    }
)
DIAGRAM_FOCUS_TYPES = (
    "circle_map",
    "bubble_map",
    "double_bubble_map",
    "tree_map",
    "brace_map",
    "flow_map",
    "multi_flow_map",
    "bridge_map",
    "mindmap",
    "concept_map",
)
FOCUS_KEYS = frozenset(
    {f"diagram-{name}" for name in DIAGRAM_FOCUS_TYPES}
    | {
        # Archived settings buttons. Older courses may still name them.
        "mindmap-v1",
        "mindmap-v2",
        "mindmap-v3",
        "auth-login",
        "auth-register",
        "canvas-add",
        "canvas-delete",
    }
)
MINDMAP_CANVAS_MODES = frozenset({"v2"})


def normalize_mindmap_canvas_mode(value: object) -> str | None:
    """Map leftover ``v3`` and archived classic (``legacy``) onto New canvas."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text in {"v3", "legacy"}:
        return "v2"
    if text not in MINDMAP_CANVAS_MODES:
        raise ValueError(f"Invalid mindmap_canvas_mode: {text}")
    return text


def optional_step_key(value: object, allowed: frozenset[str], label: str) -> str | None:
    """Strip empty catalog keys; reject unknown values."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text not in allowed:
        raise ValueError(f"Invalid {label}: {text}")
    return text


VOD_SPAN_MIN = 8
VOD_SPAN_MAX = 92


def optional_vod_span(value: object, label: str) -> int | None:
    """Keep a video window edge as a percent of the page, or empty."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ValueError(f"Invalid {label}")
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            number = int(text)
        except ValueError as exc:
            raise ValueError(f"Invalid {label}") from exc
    elif isinstance(value, (int, float)):
        number = int(value)
    else:
        raise ValueError(f"Invalid {label}")
    if number < VOD_SPAN_MIN or number > VOD_SPAN_MAX:
        raise ValueError(f"Invalid {label}")
    return number


def optional_notes(value: object) -> str:
    """Trim step notes; reject oversized payloads."""
    text = str(value or "").strip()
    if len(text) > 4000:
        raise ValueError("notes too long")
    return text


GLASSES_REVEALS = frozenset(
    {
        "clockwise",
        "highlight",
        "stages",
        "tree-groups",
        "tree-categories",
        "brace-groups",
        "brace-parts",
        "flow-steps",
        "flow-detail",
        "multi-stages",
        "bridge-pairs",
        "bridge-sides",
        "mind-branches",
        "mind-levels",
        "concept-out",
    }
)
GLASSES_LINE_MAX = 400


def optional_glasses_line(value: object) -> str:
    """Spoken line MindGlass shows for this slide. Blank means there is no line."""
    text = str(value or "").strip()
    if len(text) > GLASSES_LINE_MAX:
        raise ValueError("glasses_line too long")
    return text


def optional_anim_advance(value: object) -> str:
    """How the slide's animations advance. Blank means they play on their own."""
    return "click" if str(value or "").strip() == "click" else ""


def optional_voice_line(value: object) -> str:
    """Spoken line for the slide voiceover. Blank means there is no line."""
    text = str(value or "").strip()
    if len(text) > GLASSES_LINE_MAX:
        raise ValueError("voice_line too long")
    return text


def optional_glasses_reveal(value: object) -> str:
    """How the open slide plays after the glasses scan its code."""
    text = str(value or "").strip()
    if text not in GLASSES_REVEALS:
        return ""
    return text


SLIDE_LAYOUTS = frozenset({"title-slide", "title", "title-sub", "side", "caption"})


def optional_slide_layout(value: object) -> str | None:
    """Slide layout (版式). Unknown or full-page layouts store as None."""
    text = str(value or "").strip()
    return text if text in SLIDE_LAYOUTS else None


DIAGRAM_BOX_MIN = 12.0


def _box_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _box_span(value: object) -> float:
    span = _box_number(value)
    if span is None:
        return 100.0
    return min(100.0, max(DIAGRAM_BOX_MIN, span))


def _box_center(value: object, half: float) -> float:
    center = _box_number(value)
    if center is None:
        center = 50.0
    return min(100.0 - half, max(half, center))


def clean_diagram_box(value: object) -> dict[str, float] | None:
    """Diagram box on the page in percent, kept wholly on the page."""
    if not isinstance(value, dict):
        return None
    width = _box_span(value.get("w"))
    height = _box_span(value.get("h"))
    return {
        "x": round(_box_center(value.get("x"), width / 2), 1),
        "y": round(_box_center(value.get("y"), height / 2), 1),
        "w": round(width, 1),
        "h": round(height, 1),
    }


SUBTITLE_POSITIONS = frozenset({"bottom", "top"})
SUBTITLE_SIZES = frozenset({"sm", "md", "lg"})
SUBTITLE_LOOKS = frozenset({"band", "outline", "card"})
_SUBTITLE_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
_SUBTITLE_INK = {"band": "#ffffff", "outline": "#ffffff", "card": "#1c1917"}

# Narration voices on DashScope qwen3-tts-flash. Keep in step with
# frontend/src/config/trainingVoices.ts.
COURSE_VOICE_DEFAULT = "Cherry"
COURSE_VOICES = frozenset(
    {
        "Cherry",
        "Serena",
        "Chelsie",
        "Maia",
        "Elias",
        "Neil",
        "Ethan",
        "Kai",
        "Moon",
        "Jennifer",
        "Ryan",
        "Katerina",
    }
)
_COURSE_VOICE_FOLDED = {item.casefold(): item for item in COURSE_VOICES}


def _subtitle_ink(value: object, look: str) -> str:
    """Hex ink, or the look's own default when the stored color is not a hex."""
    text = str(value or "").strip()
    if _SUBTITLE_COLOR.fullmatch(text):
        return text.lower()
    return _SUBTITLE_INK.get(look, "#ffffff")


def clean_subtitle(value: object) -> dict[str, str | bool] | None:
    """Voiceover subtitle style. Unknown choices fall back to the default look."""
    if not isinstance(value, dict):
        return None
    position = str(value.get("position") or "")
    size = str(value.get("size") or "")
    look = str(value.get("look") or "")
    kept = look if look in SUBTITLE_LOOKS else "band"
    return {
        "show": value.get("show") is not False,
        "position": position if position in SUBTITLE_POSITIONS else "bottom",
        "size": size if size in SUBTITLE_SIZES else "md",
        "look": kept,
        "color": _subtitle_ink(value.get("color"), kept),
    }


def course_voice_id(value: object) -> str | None:
    """Canonical narration voice, or None when it is not one we offer."""
    return _COURSE_VOICE_FOLDED.get(str(value or "").strip().casefold())


def optional_course_voice(value: object) -> str:
    """A narration voice. Anything else falls back to Cherry."""
    return course_voice_id(value) or COURSE_VOICE_DEFAULT


GLASSES_PACE_DEFAULT = 280
GLASSES_RATE_DEFAULT = 1.0


def optional_glasses_qr(value: object) -> bool:
    """Whether this slide draws the play code. Only a real true counts."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes"}
    return False


def optional_glasses_pace(value: object) -> int:
    """Milliseconds between bubbles. Out of range falls back to the default."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return GLASSES_PACE_DEFAULT
    try:
        number = int(float(value))
    except ValueError:
        return GLASSES_PACE_DEFAULT
    return min(800, max(160, number))


def optional_glasses_rate(value: object) -> float:
    """Speech rate for the generated voice. Out of range falls back to 1."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return GLASSES_RATE_DEFAULT
    try:
        number = float(value)
    except ValueError:
        return GLASSES_RATE_DEFAULT
    if not math.isfinite(number):
        return GLASSES_RATE_DEFAULT
    return round(min(1.6, max(0.6, number)), 2)


TRANSITION_EFFECTS = frozenset(
    {
        "smooth",
        "fade",
        "cut",
        "wipe",
        "shape",
        "dissolve",
        "news",
        "wheel",
        "blinds",
        "comb",
        "uncover",
        "split",
    }
)
TRANSITION_DIRECTIONS = frozenset({"left", "right", "up", "down"})
TRANSITION_DURATION_DEFAULT = 500


def clean_transition(value: object) -> dict[str, str | int] | None:
    """Slide entrance. Unknown effects are stored as no transition."""
    if not isinstance(value, dict):
        return None
    effect = str(value.get("effect") or "").strip()
    if effect not in TRANSITION_EFFECTS:
        return None
    direction = str(value.get("direction") or "left").strip()
    if direction not in TRANSITION_DIRECTIONS:
        direction = "left"
    return {
        "effect": effect,
        "direction": direction,
        "duration": _transition_duration(value.get("duration")),
    }


OVERLAY_ANIM_EFFECTS = frozenset(
    {
        "appear",
        "fade",
        "fly",
        "wipe",
        "blinds",
        "zoom",
        "float",
        "box",
        "pulse",
        "spin",
        "teeter",
        "fadeOut",
        "flyOut",
        "zoomOut",
        "ring",
    }
)
_OVERLAY_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def clean_overlay_anim(value: object) -> dict[str, str | int] | None:
    """One slide-object entrance. Unknown effects are dropped."""
    if not isinstance(value, dict):
        return None
    effect = str(value.get("effect") or "").strip()
    if effect not in OVERLAY_ANIM_EFFECTS:
        return None
    row: dict[str, str | int] = {
        "effect": effect,
        "duration": _transition_duration(value.get("duration")),
        "order": _anim_order(value.get("order")),
    }
    row.update(anim_voice_sync(value))
    if value.get("start") in {"click", "with"}:
        row["start"] = str(value.get("start"))
    return row


def clean_overlay_fill(value: object) -> str | None:
    """Text-box fill: clear, or one hex colour."""
    if value == "none":
        return "none"
    if isinstance(value, str) and _OVERLAY_COLOR.match(value.strip()):
        return value.strip().lower()
    return None


def tidy_overlay(row: dict[str, Any]) -> None:
    """Keep an object's entrance, fill, and shadow in the stored shape."""
    anim = clean_overlay_anim(row.get("anim"))
    if anim is None:
        row.pop("anim", None)
    else:
        row["anim"] = anim
    fill = clean_overlay_fill(row.get("fill"))
    if fill is None:
        row.pop("fill", None)
    else:
        row["fill"] = fill
    if row.get("shadow") is True or row.get("shadow") is False:
        row["shadow"] = bool(row.get("shadow"))
    else:
        row.pop("shadow", None)


NODE_ANIM_EFFECTS = frozenset(
    {
        "appear",
        "fade",
        "fly",
        "wipe",
        "blinds",
        "zoom",
        "float",
        "box",
        "pulse",
        "teeter",
        "ring",
    }
)
NODE_ANIM_MAX = 200


def clean_node_anims(value: object) -> list[dict[str, str | int]]:
    """Per-node diagram entrances and canvas-control motions.

    One entry per target, unknown effects dropped. A diagram node may start
    with the entrance before it and never waits for a click. A canvas control
    (``chrome:``) keeps its visible name and may wait for a click.
    """
    if not isinstance(value, list):
        return []
    cleaned: list[dict[str, str | int]] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, dict):
            continue
        node = str(item.get("node") or "").strip()[:128]
        effect = str(item.get("effect") or "").strip()
        if not node or node in seen or effect not in NODE_ANIM_EFFECTS:
            continue
        seen.add(node)
        row: dict[str, str | int] = {
            "node": node,
            "effect": effect,
            "duration": _transition_duration(item.get("duration")),
            "order": _anim_order(item.get("order")),
        }
        row.update(anim_voice_sync(item))
        if node.startswith("chrome:"):
            label = str(item.get("label") or "").replace("\n", " ").strip()[:48]
            if label:
                row["label"] = label
        if item.get("start") == "with" or (node.startswith("chrome:") and item.get("start") == "click"):
            row["start"] = "with" if item.get("start") == "with" else "click"
        cleaned.append(row)
        if len(cleaned) >= NODE_ANIM_MAX:
            break
    return cleaned


ANIM_AT_MAX_MS = 600_000
ANIM_CUE_MAX = 999


def _whole_number(value: object, upper: int) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    return min(upper, max(0, int(value)))


def anim_voice_sync(item: dict[str, object]) -> dict[str, int]:
    """Start time (ms into the voiceover) and subtitle phrase an entrance is synced to."""
    at = _whole_number(item.get("at"), ANIM_AT_MAX_MS)
    cue = _whole_number(item.get("cue"), ANIM_CUE_MAX)
    if at is None or cue is None:
        return {}
    return {"at": at, "cue": cue}


def _anim_order(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return min(10_000, max(0, int(value)))


def _transition_duration(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return TRANSITION_DURATION_DEFAULT
    try:
        number = int(float(value))
    except ValueError:
        return TRANSITION_DURATION_DEFAULT
    return min(2000, max(200, number))


DOUBLE_BUBBLE_COURSE_ID = "6f2a1c90-db01-4000-8000-00000000db01"
DOUBLE_BUBBLE_STEP_ID = "6f2a1c90-db01-4000-8000-00000000db02"
DOUBLE_BUBBLE_COVER_ID = "6f2a1c90-db01-4000-8000-00000000db03"

DOUBLE_BUBBLE_TITLE = {
    "zh": "双气泡图教程",
    "en": "Double Bubble Map tutorial",
}
DOUBLE_BUBBLE_DESCRIPTION = {
    "zh": "对比辨析两个对象。",
    "en": "Compare and contrast two topics.",
}
DOUBLE_BUBBLE_OPTIONS = [
    {"id": "ice-water", "label": "ice vs water", "item_a": "ice", "item_b": "water"},
    {"id": "ipv4-ipv6", "label": "IPv4 vs IPv6", "item_a": "IPv4", "item_b": "IPv6"},
]

IMAGE_MIME = frozenset({"image/png", "image/jpeg", "image/webp"})
SLIDE_MIME = IMAGE_MIME | frozenset({"application/pdf"})
VIDEO_MIME = frozenset({"video/mp4", "video/webm", "video/quicktime"})
MEDIA_MIME = SLIDE_MIME | VIDEO_MIME
AUDIO_MIME = frozenset(
    {
        "audio/mpeg",
        "audio/mp3",
        "audio/mp4",
        "audio/wav",
        "audio/x-wav",
        "audio/webm",
    }
)

ROLE_MIME = {
    "cover": IMAGE_MIME,
    "slide": SLIDE_MIME,
    "video": VIDEO_MIME,
    "media": MEDIA_MIME,
    "thumb": IMAGE_MIME,
    "voice": AUDIO_MIME,
    "music": AUDIO_MIME,
    "mascot": frozenset({"image/webp"}),
}
ROLE_MAX_BYTES = {
    "cover": 20 * 1024 * 1024,
    "slide": 20 * 1024 * 1024,
    "video": 100 * 1024 * 1024,
    "media": 100 * 1024 * 1024,
    "thumb": 2 * 1024 * 1024,
    "voice": 15 * 1024 * 1024,
    "music": 15 * 1024 * 1024,
    "mascot": 15 * 1024 * 1024,
}
