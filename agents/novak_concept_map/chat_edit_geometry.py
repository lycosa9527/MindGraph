"""
Deterministic 2D placement and collision-free geometry for Novak conversational edits.

Computes clean, zero-overlap coordinates for incrementally added concept nodes,
linking phrases, and 3-node mutually-related expansion clusters around an anchor
node — keeping untouched canvas nodes stationary so users retain spatial context.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from agents.novak_concept_map.layout_engine import estimate_text_box

CLEARANCE_PX = 24.0
DEFAULT_CONCEPT_W = 128.0
DEFAULT_CONCEPT_H = 42.0
DEFAULT_PHRASE_W = 84.0
DEFAULT_PHRASE_H = 26.0


@dataclass
class RectBox:
    """Axis-aligned 2D bounding box in canvas coordinates."""

    node_id: str
    x: float
    y: float
    width: float
    height: float
    is_phrase: bool = False

    @property
    def cx(self) -> float:
        """Horizontal center coordinate."""
        return self.x + self.width / 2.0

    @property
    def cy(self) -> float:
        """Vertical center coordinate."""
        return self.y + self.height / 2.0

    @property
    def right(self) -> float:
        """Right edge coordinate."""
        return self.x + self.width

    @property
    def bottom(self) -> float:
        """Bottom edge coordinate."""
        return self.y + self.height


@dataclass(frozen=True)
class TriadSpec:
    """Inputs needed to place a 3-node mutually-related expansion cluster."""

    anchor: RectBox
    concept_ids: tuple[str, str, str]
    concept_sizes: dict[str, tuple[float, float]]
    outward_phrases: list[tuple[str, tuple[str, ...], tuple[float, float]]]
    inter_phrases: list[tuple[str, str, str, tuple[float, float]]]


def estimate_concept_size(label: str, *, is_root: bool = False) -> tuple[float, float]:
    """Estimate single-line concept box matching ConceptNode.vue width caps."""
    return estimate_text_box(
        label,
        font_size=17.0 if is_root else 15.0,
        h_pad=46.0 if is_root else 42.0,
        v_pad=18.0 if is_root else 16.0,
        min_width=96.0 if is_root else 88.0,
        max_width=460.0,
    )


def estimate_phrase_size(label: str) -> tuple[float, float]:
    """Estimate linking phrase box matching LinkingPhraseNode.vue width caps."""
    return estimate_text_box(
        label,
        font_size=13.0,
        h_pad=22.0,
        v_pad=10.0,
        min_width=44.0,
        max_width=200.0,
    )


def extract_existing_boxes(
    nodes: list[dict[str, Any]],
    measured_dims: dict[str, dict[str, float]] | None = None,
) -> dict[str, RectBox]:
    """Build bounding boxes for all current canvas nodes using real or estimated sizes."""
    boxes: dict[str, RectBox] = {}
    dims = measured_dims or {}
    for node in nodes:
        node_id = str(node.get("id") or "").strip()
        if not node_id:
            continue
        pos = node.get("position")
        x = float(pos.get("x", 0.0)) if isinstance(pos, dict) else 0.0
        y = float(pos.get("y", 0.0)) if isinstance(pos, dict) else 0.0
        node_type = str(node.get("type") or "")
        is_phrase = node_type == "linking_phrase"
        raw_data = node.get("data")
        data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else {}
        raw_style = node.get("style")
        style: dict[str, Any] = raw_style if isinstance(raw_style, dict) else {}
        text = str(node.get("text") or "")

        measured = dims.get(node_id)
        if (
            isinstance(measured, dict)
            and float(measured.get("width") or 0) > 0
            and float(measured.get("height") or 0) > 0
        ):
            width = float(measured["width"])
            height = float(measured["height"])
        elif float(style.get("width") or 0) > 0 and float(style.get("height") or 0) > 0:
            width = float(style["width"])
            height = float(style["height"])
        elif (
            float(data.get("estimatedWidth") or 0) > 0
            and float(data.get("estimatedHeight") or 0) > 0
        ):
            width = float(data["estimatedWidth"])
            height = float(data["estimatedHeight"])
        elif is_phrase:
            width, height = estimate_phrase_size(text)
        else:
            is_root = data.get("novakRole") == "root"
            width, height = estimate_concept_size(text, is_root=is_root)

        boxes[node_id] = RectBox(
            node_id=node_id,
            x=x,
            y=y,
            width=width,
            height=height,
            is_phrase=is_phrase,
        )
    return boxes


def overlap_area_with_clearance(a: RectBox, b: RectBox, clearance: float = CLEARANCE_PX) -> float:
    """Return overlapping area (in px^2) when both boxes are inflated by half-clearance."""
    ox = min(a.right, b.right) - max(a.x, b.x) + clearance
    oy = min(a.bottom, b.bottom) - max(a.y, b.y) + clearance
    if ox <= 0.0 or oy <= 0.0:
        return 0.0
    return ox * oy


def _total_collision_area(
    candidates: list[RectBox],
    obstacles: list[RectBox],
    clearance: float = CLEARANCE_PX,
) -> float:
    """Sum pairwise collision area between candidate boxes and existing obstacles."""
    area = 0.0
    for cand in candidates:
        for obs in obstacles:
            if obs.node_id == cand.node_id:
                continue
            area += overlap_area_with_clearance(cand, obs, clearance)
    for idx, first in enumerate(candidates):
        for second in candidates[idx + 1 :]:
            area += overlap_area_with_clearance(first, second, clearance * 0.75)
    return area


def _canvas_centroid(boxes: list[RectBox]) -> tuple[float, float]:
    """Compute geometric centroid of existing boxes for outward direction preference."""
    if not boxes:
        return 0.0, 0.0
    return (
        sum(box.cx for box in boxes) / len(boxes),
        sum(box.cy for box in boxes) / len(boxes),
    )


def _push_box_free(
    box: RectBox,
    obstacles: list[RectBox],
    clearance: float = CLEARANCE_PX,
    max_passes: int = 8,
) -> RectBox:
    """Nudge a newly created box away from any overlapping existing box."""
    cur = RectBox(box.node_id, box.x, box.y, box.width, box.height, box.is_phrase)
    for _ in range(max_passes):
        moved = False
        for obs in obstacles:
            if obs.node_id == cur.node_id:
                continue
            ox = min(cur.right, obs.right) - max(cur.x, obs.x) + clearance
            oy = min(cur.bottom, obs.bottom) - max(cur.y, obs.y) + clearance
            if ox <= 0.0 or oy <= 0.0:
                continue
            moved = True
            if ox <= oy:
                step = ox + 4.0
                cur.x += step if cur.cx >= obs.cx else -step
            else:
                step = oy + 4.0
                cur.y += step if cur.cy >= obs.cy else -step
        if not moved:
            break
    cur.x = round(cur.x, 1)
    cur.y = round(cur.y, 1)
    return cur


def place_linking_phrase_between(
    phrase_id: str,
    width: float,
    height: float,
    sources: list[RectBox],
    targets: list[RectBox],
    obstacles: list[RectBox],
) -> RectBox:
    """Place a linking phrase cleanly near the midpoint of its connected concepts."""
    endpoints = [*sources, *targets]
    if not endpoints:
        return _push_box_free(RectBox(phrase_id, 200.0, 200.0, width, height, True), obstacles)

    avg_sx = sum(box.cx for box in sources) / len(sources) if sources else endpoints[0].cx
    avg_sy = sum(box.cy for box in sources) / len(sources) if sources else endpoints[0].cy
    avg_tx = sum(box.cx for box in targets) / len(targets) if targets else endpoints[-1].cx
    avg_ty = sum(box.cy for box in targets) / len(targets) if targets else endpoints[-1].cy

    mid_x = (avg_sx + avg_tx) / 2.0
    mid_y = (avg_sy + avg_ty) / 2.0

    dx = avg_tx - avg_sx
    dy = avg_ty - avg_sy
    length = math.hypot(dx, dy)
    if length < 1.0:
        px, py = 0.0, 1.0
    else:
        px, py = -dy / length, dx / length

    # Same-row pair: prefer sitting cleanly below midpoint when endpoints are close.
    offsets: list[tuple[float, float]] = [(0.0, 0.0)]
    if abs(dy) <= 30.0:
        offsets.extend([(0.0, 48.0), (0.0, -48.0), (0.0, 88.0), (0.0, -88.0)])
    for dist in (42.0, 84.0, 128.0, 176.0):
        offsets.append((px * dist, py * dist))
        offsets.append((-px * dist, -py * dist))

    best_box = RectBox(phrase_id, mid_x - width / 2.0, mid_y - height / 2.0, width, height, True)
    best_score = float("inf")
    for idx, (ox, oy) in enumerate(offsets):
        cand = RectBox(
            phrase_id,
            round(mid_x + ox - width / 2.0, 1),
            round(mid_y + oy - height / 2.0, 1),
            width,
            height,
            True,
        )
        col = _total_collision_area([cand], obstacles, clearance=16.0)
        score = col * 100.0 + idx * 5.0
        if score < best_score:
            best_score = score
            best_box = cand
            if col <= 0.0:
                break

    if _total_collision_area([best_box], obstacles, clearance=14.0) > 0.0:
        return _push_box_free(best_box, obstacles, clearance=16.0)
    return best_box


def place_single_concept(
    concept_id: str,
    width: float,
    height: float,
    anchor: RectBox | None,
    direction: str,
    obstacles: list[RectBox],
) -> RectBox:
    """Place one new concept near its anchor (or open canvas margin) with zero overlap."""
    if anchor is None:
        if not obstacles:
            return RectBox(concept_id, 240.0, 200.0, width, height)
        max_bottom = max(box.bottom for box in obstacles)
        mean_cx = sum(box.cx for box in obstacles) / len(obstacles)
        cand = RectBox(concept_id, round(mean_cx - width / 2.0, 1), round(max_bottom + 90.0, 1), width, height)
        return _push_box_free(cand, obstacles)

    if direction == "to_anchor":
        deltas = [
            (0.0, -(anchor.height + 132.0)),
            (180.0, -(anchor.height + 120.0)),
            (-180.0, -(anchor.height + 120.0)),
            (-(width + 130.0), 0.0),
            (anchor.width + 130.0, 0.0),
            (0.0, anchor.height + 132.0),
        ]
    else:
        deltas = [
            (0.0, anchor.height + 132.0),
            (175.0, anchor.height + 128.0),
            (-175.0, anchor.height + 128.0),
            (anchor.width + 140.0, 0.0),
            (-(width + 140.0), 0.0),
            (0.0, anchor.height + 240.0),
            (290.0, anchor.height + 140.0),
            (-290.0, anchor.height + 140.0),
            (0.0, -(height + 132.0)),
        ]

    best_box = RectBox(concept_id, anchor.cx - width / 2.0, anchor.bottom + 132.0, width, height)
    best_score = float("inf")
    for idx, (dx, dy) in enumerate(deltas):
        cx = anchor.cx + dx
        cy = anchor.cy + dy
        cand = RectBox(
            concept_id,
            round(cx - width / 2.0, 1),
            round(cy - height / 2.0, 1),
            width,
            height,
        )
        col = _total_collision_area([cand], obstacles, clearance=CLEARANCE_PX)
        score = col * 100.0 + idx * 8.0
        if score < best_score:
            best_score = score
            best_box = cand
            if col <= 0.0:
                break

    if _total_collision_area([best_box], obstacles, clearance=CLEARANCE_PX) > 0.0:
        return _push_box_free(best_box, obstacles, clearance=CLEARANCE_PX)
    return best_box


def _spread_phrase_row(boxes: list[RectBox], min_gap: float = 28.0) -> None:
    """Ensure horizontal phrase row boxes do not touch each other."""
    if len(boxes) <= 1:
        return
    ordered = sorted(boxes, key=lambda b: b.cx)
    orig_mean = sum(b.cx for b in ordered) / len(ordered)
    changed = False
    for idx in range(1, len(ordered)):
        prev = ordered[idx - 1]
        curr = ordered[idx]
        min_x = prev.right + min_gap
        if curr.x < min_x:
            curr.x = min_x
            changed = True
    if changed:
        new_mean = sum(b.cx for b in ordered) / len(ordered)
        shift = orig_mean - new_mean
        for box in ordered:
            box.x = round(box.x + shift, 1)


def _spread_phrase_column(boxes: list[RectBox], min_gap: float = 24.0) -> None:
    """Ensure vertical phrase column boxes do not touch each other."""
    if len(boxes) <= 1:
        return
    ordered = sorted(boxes, key=lambda b: b.cy)
    orig_mean = sum(b.cy for b in ordered) / len(ordered)
    changed = False
    for idx in range(1, len(ordered)):
        prev = ordered[idx - 1]
        curr = ordered[idx]
        min_y = prev.bottom + min_gap
        if curr.y < min_y:
            curr.y = min_y
            changed = True
    if changed:
        new_mean = sum(b.cy for b in ordered) / len(ordered)
        shift = orig_mean - new_mean
        for box in ordered:
            box.y = round(box.y + shift, 1)


def _build_horizontal_triad_layout(
    spec: TriadSpec,
    *,
    vertical_sign: float,
    radial_extra: float,
    lateral_shift: float,
) -> dict[str, RectBox]:
    """Lay out [N1, N2, N3] horizontally below (+1) or above (-1) the anchor."""
    c1, c2, c3 = spec.concept_ids
    w1, h1 = spec.concept_sizes[c1]
    w2, h2 = spec.concept_sizes[c2]
    w3, h3 = spec.concept_sizes[c3]

    gap12 = 112.0
    gap23 = 112.0
    for _pid, src, tgt, (pw, _ph) in spec.inter_phrases:
        pair = {src, tgt}
        if pair == {c1, c2}:
            gap12 = max(gap12, pw + 56.0)
        elif pair == {c2, c3}:
            gap23 = max(gap23, pw + 56.0)

    total_w = w1 + gap12 + w2 + gap23 + w3
    row_center_x = spec.anchor.cx + lateral_shift
    x1 = row_center_x - total_w / 2.0
    x2 = x1 + w1 + gap12
    x3 = x2 + w2 + gap23

    max_h = max(h1, h2, h3)
    if vertical_sign > 0:
        row_cy = spec.anchor.bottom + 158.0 + radial_extra + max_h / 2.0
        phrase_cy = spec.anchor.bottom + 68.0 + radial_extra * 0.45
    else:
        row_cy = spec.anchor.y - (158.0 + radial_extra + max_h / 2.0)
        phrase_cy = spec.anchor.y - (68.0 + radial_extra * 0.45)

    placed: dict[str, RectBox] = {
        c1: RectBox(c1, round(x1, 1), round(row_cy - h1 / 2.0, 1), w1, h1),
        c2: RectBox(c2, round(x2, 1), round(row_cy - h2 / 2.0, 1), w2, h2),
        c3: RectBox(c3, round(x3, 1), round(row_cy - h3 / 2.0, 1), w3, h3),
    }

    outward_boxes: list[RectBox] = []
    for pid, targets, (pw, ph) in spec.outward_phrases:
        target_boxes = [placed[tid] for tid in targets if tid in placed]
        avg_tx = (
            sum(tb.cx for tb in target_boxes) / len(target_boxes)
            if target_boxes
            else row_center_x
        )
        px = (spec.anchor.cx + avg_tx) / 2.0 if len(target_boxes) == 1 else avg_tx
        pbox = RectBox(pid, round(px - pw / 2.0, 1), round(phrase_cy - ph / 2.0, 1), pw, ph, True)
        placed[pid] = pbox
        outward_boxes.append(pbox)
    _spread_phrase_row(outward_boxes, min_gap=30.0)

    outer_offset = 0.0
    for pid, src, tgt, (pw, ph) in spec.inter_phrases:
        sbox = placed[src]
        tbox = placed[tgt]
        pair = {src, tgt}
        if pair in ({c1, c2}, {c2, c3}):
            left_b, right_b = (sbox, tbox) if sbox.cx <= tbox.cx else (tbox, sbox)
            mid_x = (left_b.right + right_b.x) / 2.0
            placed[pid] = RectBox(
                pid, round(mid_x - pw / 2.0, 1), round(row_cy - ph / 2.0, 1), pw, ph, True
            )
        else:
            # Non-adjacent link (N1 <-> N3): arc cleanly outside the row beyond N2.
            if vertical_sign > 0:
                py = row_cy + max_h / 2.0 + 48.0 + outer_offset
            else:
                py = row_cy - max_h / 2.0 - 48.0 - ph - outer_offset
            outer_offset += ph + 30.0
            placed[pid] = RectBox(
                pid, round(placed[c2].cx - pw / 2.0, 1), round(py, 1), pw, ph, True
            )

    return placed


def _build_vertical_triad_layout(
    spec: TriadSpec,
    *,
    horizontal_sign: float,
    radial_extra: float,
    lateral_shift: float,
) -> dict[str, RectBox]:
    """Lay out [N1, N2, N3] vertically to the right (+1) or left (-1) of the anchor."""
    c1, c2, c3 = spec.concept_ids
    w1, h1 = spec.concept_sizes[c1]
    w2, h2 = spec.concept_sizes[c2]
    w3, h3 = spec.concept_sizes[c3]
    max_w = max(w1, w2, w3)

    gap12 = 96.0
    gap23 = 96.0
    for _pid, src, tgt, (_pw, ph) in spec.inter_phrases:
        pair = {src, tgt}
        if pair == {c1, c2}:
            gap12 = max(gap12, ph + 62.0)
        elif pair == {c2, c3}:
            gap23 = max(gap23, ph + 62.0)

    total_h = h1 + gap12 + h2 + gap23 + h3
    col_center_y = spec.anchor.cy + lateral_shift
    y1 = col_center_y - total_h / 2.0
    y2 = y1 + h1 + gap12
    y3 = y2 + h2 + gap23

    if horizontal_sign > 0:
        col_x = spec.anchor.right + 195.0 + radial_extra
        phrase_cx = spec.anchor.right + 92.0 + radial_extra * 0.45
    else:
        col_x = spec.anchor.x - (195.0 + radial_extra + max_w)
        phrase_cx = spec.anchor.x - (92.0 + radial_extra * 0.45)

    placed: dict[str, RectBox] = {
        c1: RectBox(c1, round(col_x + (max_w - w1) / 2.0, 1), round(y1, 1), w1, h1),
        c2: RectBox(c2, round(col_x + (max_w - w2) / 2.0, 1), round(y2, 1), w2, h2),
        c3: RectBox(c3, round(col_x + (max_w - w3) / 2.0, 1), round(y3, 1), w3, h3),
    }

    outward_boxes: list[RectBox] = []
    for pid, targets, (pw, ph) in spec.outward_phrases:
        target_boxes = [placed[tid] for tid in targets if tid in placed]
        avg_ty = (
            sum(tb.cy for tb in target_boxes) / len(target_boxes)
            if target_boxes
            else col_center_y
        )
        py = (spec.anchor.cy + avg_ty) / 2.0 if len(target_boxes) == 1 else avg_ty
        pbox = RectBox(pid, round(phrase_cx - pw / 2.0, 1), round(py - ph / 2.0, 1), pw, ph, True)
        placed[pid] = pbox
        outward_boxes.append(pbox)
    _spread_phrase_column(outward_boxes, min_gap=24.0)

    outer_offset = 0.0
    for pid, src, tgt, (pw, ph) in spec.inter_phrases:
        sbox = placed[src]
        tbox = placed[tgt]
        pair = {src, tgt}
        if pair in ({c1, c2}, {c2, c3}):
            top_b, bot_b = (sbox, tbox) if sbox.cy <= tbox.cy else (tbox, sbox)
            mid_y = (top_b.bottom + bot_b.y) / 2.0
            mid_x = (top_b.cx + bot_b.cx) / 2.0
            placed[pid] = RectBox(
                pid, round(mid_x - pw / 2.0, 1), round(mid_y - ph / 2.0, 1), pw, ph, True
            )
        else:
            if horizontal_sign > 0:
                px = col_x + max_w + 46.0 + outer_offset
            else:
                px = col_x - 46.0 - pw - outer_offset
            outer_offset += pw + 26.0
            placed[pid] = RectBox(
                pid, round(px, 1), round(placed[c2].cy - ph / 2.0, 1), pw, ph, True
            )

    return placed


def place_expanded_triad(
    spec: TriadSpec,
    obstacles: list[RectBox],
) -> dict[str, RectBox]:
    """
    Place 3 mutually-related concepts and their linking phrases in the cleanest open
    outward sector around `spec.anchor` without colliding with existing canvas nodes.
    """
    map_cx, map_cy = _canvas_centroid(obstacles)
    outward_dx = spec.anchor.cx - map_cx
    outward_dy = spec.anchor.cy - map_cy

    # Order preferred sectors: downward first (Novak hierarchy), then outward away from map center.
    sector_order = ["down", "right", "left", "up"]
    if outward_dx > 90.0:
        sector_order = ["down", "right", "up", "left"]
    elif outward_dx < -90.0:
        sector_order = ["down", "left", "up", "right"]
    elif outward_dy < -140.0:
        sector_order = ["up", "right", "left", "down"]

    best_layout: dict[str, RectBox] = {}
    best_score = float("inf")

    for sector_rank, sector in enumerate(sector_order):
        for radial_extra in (0.0, 90.0, 190.0, 300.0):
            for lateral_shift in (0.0, 120.0, -120.0, 240.0, -240.0):
                if sector == "down":
                    cand_map = _build_horizontal_triad_layout(
                        spec,
                        vertical_sign=1.0,
                        radial_extra=radial_extra,
                        lateral_shift=lateral_shift,
                    )
                elif sector == "up":
                    cand_map = _build_horizontal_triad_layout(
                        spec,
                        vertical_sign=-1.0,
                        radial_extra=radial_extra,
                        lateral_shift=lateral_shift,
                    )
                elif sector == "right":
                    cand_map = _build_vertical_triad_layout(
                        spec,
                        horizontal_sign=1.0,
                        radial_extra=radial_extra,
                        lateral_shift=lateral_shift,
                    )
                else:
                    cand_map = _build_vertical_triad_layout(
                        spec,
                        horizontal_sign=-1.0,
                        radial_extra=radial_extra,
                        lateral_shift=lateral_shift,
                    )

                cand_list = list(cand_map.values())
                collision = _total_collision_area(cand_list, obstacles, clearance=CLEARANCE_PX)
                penalty = (
                    collision * 200.0
                    + sector_rank * 45.0
                    + radial_extra * 0.35
                    + abs(lateral_shift) * 0.22
                )
                if penalty < best_score:
                    best_score = penalty
                    best_layout = cand_map
                if collision <= 0.0 and radial_extra == 0.0 and lateral_shift == 0.0:
                    return cand_map

    # Final safety sweep on ONLY the newly placed boxes so 0 overlap is guaranteed.
    settled: dict[str, RectBox] = {}
    running_obstacles = list(obstacles)
    for node_id, box in best_layout.items():
        clean = _push_box_free(box, running_obstacles, clearance=18.0)
        settled[node_id] = clean
        running_obstacles.append(clean)
    return settled
