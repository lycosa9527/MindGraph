"""
Pure-Python Novak-tailored Sugiyama layered layout engine (zero external binaries).

Computes clean, deterministic 2D coordinates, box sizes, and side handles for
CXL-isomorphic bipartite concept maps:
- Accurate CJK + Latin text dimension estimation
- Strict top-down Novak hierarchy row locking by concept.level
- Atomic horizontal definition chain alignment (rank=same)
- Branch-group permutation optimization + Sugiyama barycenter crossing reduction
- Centroid relaxation with symmetric zero-overlap collision resolution
- Outer left/right corridor routing for upward or long-span cross-links
"""

from __future__ import annotations

import itertools
import math
import re
from collections import defaultdict
from dataclasses import dataclass

from agents.novak_concept_map.schema import (
    BipartiteConceptMap,
    BipartiteEdge,
    BipartiteLinkingPhrase,
    EdgeRouteLayout,
    HandleSide,
    NodeBoxLayout,
    NovakConcept,
    NovakLayoutResult,
)

_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\u3000-\u303f\uff00-\uffef]")

FOCUS_NODE_ID = "focus-question"


@dataclass(frozen=True)
class LayoutConfig:
    """Spacing and sizing constants tuned for MindGraph straight-line rendering."""

    top_margin: float = 16.0
    left_margin: float = 48.0
    focus_to_root_gap: float = 34.0
    concept_row_step: float = 148.0
    concept_h_gap: float = 64.0
    chain_h_gap: float = 32.0
    phrase_h_gap: float = 44.0
    corridor_h_gap: float = 84.0
    corridor_v_gap: float = 32.0
    relaxation_passes: int = 4
    enable_organic_stagger: bool = True
    organic_stagger_max_px: float = 46.0


def _char_visual_width(char: str, font_size: float) -> float:
    """Estimate rendered bold glyph width in px for CJK and Latin characters."""
    if char.isspace():
        return font_size * 0.34
    if _CJK_RE.match(char):
        return font_size * 1.16
    if char.isupper():
        return font_size * 0.74
    return font_size * 0.62


def estimate_text_box(
    text: str,
    *,
    font_size: float,
    h_pad: float,
    v_pad: float,
    min_width: float,
    max_width: float,
) -> tuple[float, float]:
    """Estimate rendered (width, height) in px accounting for CSS line wrapping."""
    cleaned = text.strip() or " "
    raw_text_width = sum(_char_visual_width(char, font_size) for char in cleaned)
    max_inner = max(24.0, max_width - h_pad)
    if raw_text_width <= max_inner:
        width = max(min_width, raw_text_width + h_pad)
        height = font_size * 1.45 + v_pad
        return round(width, 1), round(height, 1)

    lines = max(1, math.ceil(raw_text_width / max_inner))
    # When CSS wraps text inside `max-width`, line 1 fills near `max_inner` rather
    # than shrinking to `raw_text_width / lines`; keep box width accurate so banners
    # stay centered and never collide with neighbors.
    width = max(min_width, min(max_width, max_inner + h_pad))
    height = lines * (font_size * 1.42) + v_pad
    return round(width, 1), round(height, 1)


def _format_focus_banner_text(focus_question: str, language: str) -> str:
    """Format the top focus-question banner label consistently with MindGraph."""
    stripped = focus_question.strip()
    is_zh = language.lower().startswith("zh")
    prefix = "焦点问题：" if is_zh else "Focus question: "
    if stripped.startswith(prefix):
        return stripped
    return f"{prefix}{stripped}"


def _build_node_dimensions(
    bipartite: BipartiteConceptMap,
    root_id: str | None,
) -> dict[str, tuple[float, float]]:
    """Precompute estimated (width, height) for focus banner, concepts, and phrases."""
    dims: dict[str, tuple[float, float]] = {}

    banner_text = _format_focus_banner_text(bipartite.focus_question, bipartite.language)
    dims[FOCUS_NODE_ID] = estimate_text_box(
        banner_text,
        font_size=15.0,
        h_pad=56.0,
        v_pad=24.0,
        min_width=240.0,
        max_width=640.0,
    )

    for concept in bipartite.concepts:
        is_root = concept.id == root_id
        # Match ConceptNode.vue's wide single-line cap (480px) so long Chinese/English
        # noun phrases are sized accurately as single lines without phantom wrapping.
        dims[concept.id] = estimate_text_box(
            concept.label,
            font_size=17.0 if is_root else 15.0,
            h_pad=46.0 if is_root else 42.0,
            v_pad=18.0 if is_root else 16.0,
            min_width=96.0 if is_root else 88.0,
            max_width=480.0,
        )

    for phrase in bipartite.linking_phrases:
        # LinkingPhraseNode.vue renders single-line text; use a wide cap (400px) so
        # long Chinese linking phrases never underestimate width and collide in export.
        dims[phrase.id] = estimate_text_box(
            phrase.label,
            font_size=13.0,
            h_pad=26.0,
            v_pad=12.0,
            min_width=44.0,
            max_width=400.0,
        )

    return dims


@dataclass
class _RowUnit:
    """Atomic horizontal sequence on a concept row (single node, chain, or virtual channel)."""

    unit_id: str
    member_ids: list[str]
    concept_ids: list[str]
    branch_group: str
    total_width: float
    original_index: int
    is_dummy: bool = False


def _classify_phrases(
    bipartite: BipartiteConceptMap,
    concept_map: dict[str, NovakConcept],
) -> tuple[
    list[BipartiteLinkingPhrase],
    dict[int, list[BipartiteLinkingPhrase]],
    list[BipartiteLinkingPhrase],
]:
    """
    Partition linking phrases into:
    1. horizontal_chains: same-level inline definition chains
    2. main_half_rows: half-layer integer key k -> phrases positioned between level k and k+1
    3. corridor_phrases: upward or long-span (>=3 levels) bypass phrases
    """
    horizontal_chains: list[BipartiteLinkingPhrase] = []
    main_half_rows: dict[int, list[BipartiteLinkingPhrase]] = defaultdict(list)
    corridor_phrases: list[BipartiteLinkingPhrase] = []

    for phrase in bipartite.linking_phrases:
        src_levels = [concept_map[cid].level for cid in phrase.source_ids if cid in concept_map]
        tgt_levels = [concept_map[cid].level for cid in phrase.target_ids if cid in concept_map]
        if not src_levels or not tgt_levels:
            continue

        max_src = max(src_levels)
        min_src = min(src_levels)
        min_tgt = min(tgt_levels)
        max_tgt = max(tgt_levels)

        if (
            phrase.layout_hint == "horizontal_chain"
            and len(phrase.source_ids) == 1
            and len(phrase.target_ids) == 1
            and max_src == min_tgt
        ):
            horizontal_chains.append(phrase)
            continue

        # Same-level non-chain links (e.g. L2 -> L2 cross-links like 细胞呼吸 -> 光合作用)
        # sit cleanly in the half-row pocket directly below the midpoint of their two nodes
        # instead of being banished to a far-left/right outer corridor.
        if min_src == max_src == min_tgt == max_tgt:
            main_half_rows[min_tgt].append(phrase)
            continue

        # Short 1-level upward cross-links (e.g. L3 -> L2 or L2 -> L1) sit cleanly in
        # the half-row gap between the two adjacent levels instead of slashing across
        # the whole map from an outer corridor.
        if min_src == max_src and min_tgt == max_tgt and max_src - min_tgt == 1:
            main_half_rows[min_tgt].append(phrase)
            continue

        # Multi-level upward bypass links (>=2 levels up) are routed via smart
        # corridor-vs-interior pocket selection. Pure downward edges (even span >= 3)
        # stay in the main grid with virtual channel dummies so interior examples are
        # never exiled to the outer margin.
        if max_src >= min_tgt:
            corridor_phrases.append(phrase)
            continue

        half_row_index = max(min_src, min(min_tgt - 1, (max_src + min_tgt - 1) // 2))
        main_half_rows[half_row_index].append(phrase)

    return horizontal_chains, main_half_rows, corridor_phrases


def _build_concept_row_units(
    concepts_at_level: list[NovakConcept],
    horizontal_chains: list[BipartiteLinkingPhrase],
    dims: dict[str, tuple[float, float]],
    chain_gap: float,
) -> list[_RowUnit]:
    """Bundle horizontal_chain links on the same level into atomic _RowUnit blocks."""
    level_ids = {concept.id for concept in concepts_at_level}
    concept_order = {concept.id: idx for idx, concept in enumerate(concepts_at_level)}
    concept_by_id = {concept.id: concept for concept in concepts_at_level}

    next_link: dict[str, tuple[str, str]] = {}
    has_incoming: set[str] = set()
    for phrase in horizontal_chains:
        src_id = phrase.source_ids[0]
        tgt_id = phrase.target_ids[0]
        if src_id in level_ids and tgt_id in level_ids and src_id != tgt_id:
            if src_id not in next_link and tgt_id not in has_incoming:
                next_link[src_id] = (phrase.id, tgt_id)
                has_incoming.add(tgt_id)

    visited: set[str] = set()
    units: list[_RowUnit] = []
    for concept in concepts_at_level:
        if concept.id in visited:
            continue
        if concept.id in has_incoming:
            continue
        members: list[str] = [concept.id]
        chain_concepts: list[str] = [concept.id]
        visited.add(concept.id)
        cursor = concept.id
        while cursor in next_link:
            phrase_id, nxt_id = next_link[cursor]
            if nxt_id in visited:
                break
            members.append(phrase_id)
            members.append(nxt_id)
            chain_concepts.append(nxt_id)
            visited.add(nxt_id)
            cursor = nxt_id

        total_w = sum(dims[mid][0] for mid in members) + chain_gap * max(0, len(members) - 1)
        units.append(
            _RowUnit(
                unit_id=concept.id,
                member_ids=members,
                concept_ids=chain_concepts,
                branch_group=concept.branch_group,
                total_width=total_w,
                original_index=concept_order[concept.id],
            )
        )

    for concept in concepts_at_level:
        if concept.id in visited:
            continue
        visited.add(concept.id)
        units.append(
            _RowUnit(
                unit_id=concept.id,
                member_ids=[concept.id],
                concept_ids=[concept.id],
                branch_group=concept_by_id[concept.id].branch_group,
                total_width=dims[concept.id][0],
                original_index=concept_order[concept.id],
            )
        )

    return units


def _optimize_branch_order(
    bipartite: BipartiteConceptMap,
    concept_map: dict[str, NovakConcept],
) -> list[str]:
    """Choose a left-to-right ordering of branch groups minimizing cross-branch span."""
    discovered: list[str] = []
    for group in bipartite.branch_order:
        if group and group != "root" and group not in discovered:
            discovered.append(group)
    for concept in bipartite.concepts:
        if concept.branch_group and concept.branch_group != "root" and concept.branch_group not in discovered:
            discovered.append(concept.branch_group)

    if len(discovered) <= 2:
        return discovered

    pair_weights: dict[tuple[str, str], float] = defaultdict(float)
    for phrase in bipartite.linking_phrases:
        src_groups = {
            concept_map[cid].branch_group
            for cid in phrase.source_ids
            if cid in concept_map and concept_map[cid].branch_group != "root"
        }
        tgt_groups = {
            concept_map[cid].branch_group
            for cid in phrase.target_ids
            if cid in concept_map and concept_map[cid].branch_group != "root"
        }
        weight = 3.0 if phrase.is_cross_link else 1.0
        for g1 in src_groups:
            for g2 in tgt_groups:
                if g1 == g2:
                    continue
                pair = (g1, g2) if g1 < g2 else (g2, g1)
                pair_weights[pair] += weight

    if not pair_weights:
        return discovered

    if len(discovered) <= 6:
        best_order = list(discovered)
        best_cost = float("inf")
        orig_index = {name: idx for idx, name in enumerate(discovered)}
        for perm in itertools.permutations(discovered):
            if orig_index[perm[0]] > orig_index[perm[-1]]:
                continue
            pos = {name: idx for idx, name in enumerate(perm)}
            cost = sum(
                weight * ((pos[g1] - pos[g2]) ** 2)
                for (g1, g2), weight in pair_weights.items()
                if g1 in pos and g2 in pos
            )
            if cost < best_cost:
                best_cost = cost
                best_order = list(perm)
        return best_order

    ordered = [discovered[0]]
    remaining = set(discovered[1:])
    while remaining:
        last = ordered[-1]
        best_next = max(
            remaining,
            key=lambda cand: (
                pair_weights.get((last, cand) if last < cand else (cand, last), 0.0),
                -discovered.index(cand),
            ),
        )
        ordered.append(best_next)
        remaining.remove(best_next)
    return ordered


def _resolve_horizontal_overlaps(
    entries: list[tuple[str, float, float]],
    gap: float,
) -> dict[str, float]:
    """
    Resolve overlaps among (item_id, desired_center_x, width) while keeping order.

    Performs a left-to-right sweep and re-centers to preserve the original mean X.
    """
    if not entries:
        return {}
    if len(entries) == 1:
        item_id, center_x, width = entries[0]
        return {item_id: center_x - width / 2.0}

    desired_mean = sum(item[1] for item in entries) / len(entries)
    lefts: list[float] = []
    for idx, (_item_id, center_x, width) in enumerate(entries):
        left = center_x - width / 2.0
        if idx > 0:
            prev_right = lefts[idx - 1] + entries[idx - 1][2] + gap
            left = max(left, prev_right)
        lefts.append(left)

    actual_mean = sum(lefts[idx] + entries[idx][2] / 2.0 for idx in range(len(entries))) / len(entries)
    shift = desired_mean - actual_mean
    return {entries[idx][0]: lefts[idx] + shift for idx in range(len(entries))}


def _resolve_vertical_overlaps(
    entries: list[tuple[str, float, float]],
    gap: float,
) -> dict[str, float]:
    """Resolve vertical overlaps for outer-corridor phrases."""
    if not entries:
        return {}
    ordered = sorted(entries, key=lambda item: item[1])
    tops: list[float] = []
    for idx, (_item_id, center_y, height) in enumerate(ordered):
        top = center_y - height / 2.0
        if idx > 0:
            prev_bottom = tops[idx - 1] + ordered[idx - 1][2] + gap
            top = max(top, prev_bottom)
        tops.append(top)
    return {ordered[idx][0]: tops[idx] for idx in range(len(ordered))}


def _segments_intersect(
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    p4: tuple[float, float],
) -> bool:
    """Return True if open line segments (p1, p2) and (p3, p4) properly cross."""
    def cross(origin: tuple[float, float], a_pt: tuple[float, float], b_pt: tuple[float, float]) -> float:
        return (a_pt[0] - origin[0]) * (b_pt[1] - origin[1]) - (a_pt[1] - origin[1]) * (b_pt[0] - origin[0])

    d1 = cross(p3, p4, p1)
    d2 = cross(p3, p4, p2)
    d3 = cross(p1, p2, p3)
    d4 = cross(p1, p2, p4)
    return ((d1 > 1e-6 and d2 < -1e-6) or (d1 < -1e-6 and d2 > 1e-6)) and (
        (d3 > 1e-6 and d4 < -1e-6) or (d3 < -1e-6 and d4 > 1e-6)
    )


def _count_edge_crossings(
    edges: list[BipartiteEdge],
    boxes: dict[str, NodeBoxLayout],
) -> int:
    """Count pairwise proper crossings among non-incident straight edges."""
    segments: list[tuple[str, str, tuple[float, float], tuple[float, float]]] = []
    for edge in edges:
        src_box = boxes.get(edge.source)
        tgt_box = boxes.get(edge.target)
        if src_box is None or tgt_box is None:
            continue
        p1 = (src_box.x + src_box.width / 2.0, src_box.y + src_box.height / 2.0)
        p2 = (tgt_box.x + tgt_box.width / 2.0, tgt_box.y + tgt_box.height / 2.0)
        segments.append((edge.source, edge.target, p1, p2))

    crossings = 0
    total = len(segments)
    for idx in range(total):
        s1, t1, p1, p2 = segments[idx]
        for jdx in range(idx + 1, total):
            s2, t2, p3, p4 = segments[jdx]
            if s1 in (s2, t2) or t1 in (s2, t2):
                continue
            if _segments_intersect(p1, p2, p3, p4):
                crossings += 1
    return crossings


def _segment_intersects_box(
    p1: tuple[float, float],
    p2: tuple[float, float],
    rect: tuple[float, float, float, float],
    shrink: float = 2.0,
) -> bool:
    """Liang-Barsky test: return True if segment (p1, p2) pierces rect shrunk by `shrink`."""
    rx, ry, rw, rh = rect
    left = rx + shrink
    top = ry + shrink
    right = rx + rw - shrink
    bottom = ry + rh - shrink
    if left >= right or top >= bottom:
        return False

    x1, y1 = p1
    x2, y2 = p2
    dx = x2 - x1
    dy = y2 - y1
    t0 = 0.0
    t1 = 1.0
    for p_val, q_val in (
        (-dx, x1 - left),
        (dx, right - x1),
        (-dy, y1 - top),
        (dy, bottom - y1),
    ):
        if abs(p_val) < 1e-9:
            if q_val < 0.0:
                return False
        else:
            ratio = q_val / p_val
            if p_val < 0.0:
                if ratio > t1:
                    return False
                if ratio > t0:
                    t0 = ratio
            else:
                if ratio < t0:
                    return False
                if ratio < t1:
                    t1 = ratio
    return t0 <= t1


def _count_edge_node_piercings(
    edges: list[BipartiteEdge],
    boxes: dict[str, NodeBoxLayout],
    *,
    concepts_only: bool = False,
) -> int:
    """Count how many straight edges pierce unrelated node boxes."""
    obstacles = [
        (nid, (box.x, box.y, box.width, box.height))
        for nid, box in boxes.items()
        if not concepts_only or box.kind != "linking_phrase"
    ]
    piercings = 0
    for edge in edges:
        src_box = boxes.get(edge.source)
        tgt_box = boxes.get(edge.target)
        if src_box is None or tgt_box is None:
            continue
        p1 = (src_box.x + src_box.width / 2.0, src_box.y + src_box.height / 2.0)
        p2 = (tgt_box.x + tgt_box.width / 2.0, tgt_box.y + tgt_box.height / 2.0)
        for obs_id, rect in obstacles:
            if obs_id in (edge.source, edge.target):
                continue
            if _segment_intersects_box(p1, p2, rect, shrink=2.0):
                piercings += 1
    return piercings


def _boxes_clear_2d(
    box_a: tuple[float, float, float, float],
    box_b: tuple[float, float, float, float],
    clearance: float,
) -> bool:
    """Return True when two axis-aligned boxes stay separated by at least `clearance` px."""
    ax, ay, aw, ah = box_a
    bx, by, bw, bh = box_b
    ox = min(ax + aw, bx + bw) - max(ax, bx) + clearance
    oy = min(ay + ah, by + bh) - max(ay, by) + clearance
    return ox <= 0.0 or oy <= 0.0


def _phrase_rays_piercing_count(
    cand_rect: tuple[float, float, float, float],
    endpoint_boxes: list[NodeBoxLayout],
    endpoint_ids: set[str],
    phrase_id: str,
    concept_obstacles: list[NodeBoxLayout],
    other_phrases: list[NodeBoxLayout],
) -> int:
    """Count unrelated concept/phrase boxes pierced by segments connecting cand_rect to endpoints."""
    px = cand_rect[0] + cand_rect[2] / 2.0
    py = cand_rect[1] + cand_rect[3] / 2.0
    piercings = 0
    for ep in endpoint_boxes:
        ep_pt = (ep.x + ep.width / 2.0, ep.y + ep.height / 2.0)
        for obs in concept_obstacles:
            if obs.node_id in endpoint_ids or obs.node_id == phrase_id:
                continue
            if _segment_intersects_box(ep_pt, (px, py), (obs.x, obs.y, obs.width, obs.height), shrink=2.0):
                piercings += 2
        for op in other_phrases:
            if op.node_id == phrase_id:
                continue
            if _segment_intersects_box(ep_pt, (px, py), (op.x, op.y, op.width, op.height), shrink=1.0):
                piercings += 1
    return piercings


def _ray_box_border_point(
    box: NodeBoxLayout,
    target_x: float,
    target_y: float,
) -> tuple[float, float]:
    """Compute exact intersection of the ray from box center toward (target_x, target_y) with box border."""
    cx = box.x + box.width / 2.0
    cy = box.y + box.height / 2.0
    dx = target_x - cx
    dy = target_y - cy
    hw = max(1.0, box.width / 2.0)
    hh = max(1.0, box.height / 2.0)
    scale_x = abs(dx) / hw
    scale_y = abs(dy) / hh
    denom = max(scale_x, scale_y)
    if denom <= 1e-6:
        return cx, cy
    t = min(1.0, 1.0 / denom)
    return cx + dx * t, cy + dy * t


def _visible_segment_lengths_for_phrase(
    cand_box: NodeBoxLayout,
    s_box: NodeBoxLayout,
    t_box: NodeBoxLayout,
) -> tuple[float, float]:
    """Measure visible (border-to-border) segment lengths on source side and target side of phrase."""
    p_cx = cand_box.x + cand_box.width / 2.0
    p_cy = cand_box.y + cand_box.height / 2.0
    s_border = _ray_box_border_point(s_box, p_cx, p_cy)
    p_in = _ray_box_border_point(cand_box, s_border[0], s_border[1])
    t_border = _ray_box_border_point(t_box, p_cx, p_cy)
    p_out = _ray_box_border_point(cand_box, t_border[0], t_border[1])
    seg1 = math.hypot(p_in[0] - s_border[0], p_in[1] - s_border[1])
    seg2 = math.hypot(t_border[0] - p_out[0], t_border[1] - p_out[1])
    return seg1, seg2


def _segment_balance_penalty(seg1: float, seg2: float) -> float:
    """Penalize lopsided phrase placement where one connecting segment is tiny compared to the other."""
    short_seg = min(seg1, seg2)
    long_seg = max(seg1, seg2)
    penalty = 0.0
    if short_seg < 20.0:
        penalty += (20.0 - short_seg) * 18.0
    ratio = long_seg / max(8.0, short_seg)
    if ratio > 1.85:
        penalty += (ratio - 1.85) * 45.0
    return penalty


def _compute_organic_unit_y_offsets(
    levels: list[int],
    row_units_by_level: dict[int, list[_RowUnit]],
    staggered_levels: set[int],
    max_offset: float,
) -> dict[str, float]:
    """
    Assign gentle, hand-drawn-feeling vertical offsets per row unit so same-level
    concept nodes flow organically instead of sitting on a rigid horizontal ruler.

    - Level 0 (root): fixed at 0px.
    - Level 1: subtle downward cradle/arc (outer branches high, middle dips gently)
      so wide radial fans from root have naturally balanced ray lengths.
    - Level 2+: smooth non-repeating organic wave ensuring no two adjacent units
      share the exact same Y coordinate (minimum adjacent step >= 18px).
    - Wide rows already using 2-tier trident staggering keep a mild ripple only.
    """
    offsets: dict[str, float] = {}
    if max_offset <= 1.0:
        return offsets

    # Hand-tuned normalized wave presets (values in [0.0, 1.0]) inspired by CmapTools layouts.
    lvl1_presets: dict[int, tuple[float, ...]] = {
        1: (0.0,),
        2: (0.0, 0.56),
        3: (0.0, 0.84, 0.18),
        4: (0.0, 0.72, 0.96, 0.20),
        5: (0.0, 0.42, 0.98, 0.58, 0.12),
        6: (0.0, 0.48, 0.96, 0.72, 0.34, 0.08),
    }
    wave_seq: tuple[float, ...] = (0.16, 0.96, 0.38, 0.78, 0.0, 0.64, 0.24, 0.92, 0.48)

    for lvl_idx, level in enumerate(levels):
        real_units = [u for u in row_units_by_level[level] if not u.is_dummy]
        n = len(real_units)
        if level == 0 or n <= 1:
            for u in real_units:
                offsets[u.unit_id] = 0.0
            continue

        if level in staggered_levels:
            # Gentle subtle ripple only so 2-tier trident shaft geometry stays crisp.
            for idx, u in enumerate(real_units):
                offsets[u.unit_id] = round(((idx % 2) * 0.28) * max_offset, 1)
            continue

        if lvl_idx == 1:
            preset = lvl1_presets.get(n)
            if preset is not None:
                for idx, u in enumerate(real_units):
                    offsets[u.unit_id] = round(preset[idx] * max_offset, 1)
            else:
                for idx, u in enumerate(real_units):
                    pos = idx / max(1, n - 1)
                    arch = math.sin(pos * math.pi)
                    ripple = 0.18 if idx % 2 == 1 else -0.06
                    val = max(0.0, min(1.0, arch * 0.82 + ripple))
                    offsets[u.unit_id] = round(val * max_offset, 1)
            continue

        phase = (lvl_idx * 2) % len(wave_seq)
        prev_val = -1.0
        for idx, u in enumerate(real_units):
            raw_frac = wave_seq[(phase + idx) % len(wave_seq)]
            if prev_val >= 0.0 and abs(raw_frac - prev_val) < 0.36:
                raw_frac = 0.94 if prev_val < 0.5 else 0.08
            prev_val = raw_frac
            offsets[u.unit_id] = round(raw_frac * max_offset, 1)

    return offsets


def _pick_collinear_phrase_box(
    p_box: NodeBoxLayout,
    s_box: NodeBoxLayout,
    t_box: NodeBoxLayout,
    fixed_obstacles: list[NodeBoxLayout],
    placed_phrases: list[NodeBoxLayout],
) -> NodeBoxLayout:
    """
    Place a 1:1 linking phrase at the exact border-to-border visual midpoint of the
    straight ray connecting source and target whenever obstacle-free, ensuring both
    visible line segments have balanced lengths (never one long leg and one tiny stub).
    If an unrelated box sits directly on the ray, detour to the nearest balanced pocket.
    """
    s_cx, s_cy = s_box.x + s_box.width / 2.0, s_box.y + s_box.height / 2.0
    t_cx, t_cy = t_box.x + t_box.width / 2.0, t_box.y + t_box.height / 2.0
    # Anchor the collinear ray on visible box borders so wide vs narrow boxes still
    # yield equal visible connecting line lengths on both sides of the phrase!
    s_exit_x, s_exit_y = _ray_box_border_point(s_box, t_cx, t_cy)
    t_enter_x, t_enter_y = _ray_box_border_point(t_box, s_cx, s_cy)
    endpoint_ids = {s_box.node_id, t_box.node_id}
    endpoint_boxes = [s_box, t_box]

    def _is_box_clear(rect: tuple[float, float, float, float]) -> bool:
        if not all(
            _boxes_clear_2d(rect, (obs.x, obs.y, obs.width, obs.height), 14.0)
            for obs in fixed_obstacles
        ):
            return False
        return all(
            _boxes_clear_2d(rect, (other.x, other.y, other.width, other.height), 16.0)
            for other in placed_phrases
        )

    def _eval_candidate(cand: NodeBoxLayout, is_detour: int, tie_dist: float) -> tuple[int, float, int, float]:
        pierce = _phrase_rays_piercing_count(
            (cand.x, cand.y, cand.width, cand.height),
            endpoint_boxes,
            endpoint_ids,
            cand.node_id,
            fixed_obstacles,
            placed_phrases,
        )
        seg1, seg2 = _visible_segment_lengths_for_phrase(cand, s_box, t_box)
        bal_pen = round(_segment_balance_penalty(seg1, seg2), 1)
        return (pierce, bal_pen, is_detour, round(tie_dist, 1))

    best_box = p_box
    best_cost = _eval_candidate(p_box, 1, 500.0)

    # 1. Try strictly collinear points anchored between visible box borders, centered tightly around 0.50.
    for idx, t_val in enumerate((0.50, 0.54, 0.46, 0.58, 0.42, 0.62, 0.38)):
        cand_x = s_exit_x + t_val * (t_enter_x - s_exit_x) - p_box.width / 2.0
        cand_y = s_exit_y + t_val * (t_enter_y - s_exit_y) - p_box.height / 2.0
        cand_rect = (cand_x, cand_y, p_box.width, p_box.height)
        if not _is_box_clear(cand_rect):
            continue
        cand_box = NodeBoxLayout(
            node_id=p_box.node_id,
            kind=p_box.kind,
            x=cand_x,
            y=cand_y,
            width=p_box.width,
            height=p_box.height,
            corridor=p_box.corridor,
        )
        cand_cost = _eval_candidate(cand_box, 0, float(idx) * 10.0)
        if cand_cost < best_cost:
            best_cost = cand_cost
            best_box = cand_box
        if cand_cost[0] == 0 and cand_cost[1] == 0.0 and idx == 0:
            return cand_box

    # 2. If straight ray pierces an unrelated node or is severely cramped, search balanced local pockets.
    if best_cost[0] > 0 or best_cost[1] > 0.0:
        mid_x = (s_exit_x + t_enter_x) / 2.0
        mid_y = (s_exit_y + t_enter_y) / 2.0
        for dx in (-44.0, 44.0, -88.0, 88.0, -136.0, 136.0, -196.0, 196.0):
            for dy in (0.0, -24.0, 24.0, -48.0, 48.0):
                cand_x = mid_x + dx - p_box.width / 2.0
                cand_y = mid_y + dy - p_box.height / 2.0
                cand_rect = (cand_x, cand_y, p_box.width, p_box.height)
                if not _is_box_clear(cand_rect):
                    continue
                cand_box = NodeBoxLayout(
                    node_id=p_box.node_id,
                    kind=p_box.kind,
                    x=cand_x,
                    y=cand_y,
                    width=p_box.width,
                    height=p_box.height,
                    corridor=p_box.corridor,
                )
                dist = math.hypot(dx, dy)
                cand_cost = _eval_candidate(cand_box, 1, dist)
                if cand_cost < best_cost:
                    best_cost = cand_cost
                    best_box = cand_box
                    if cand_cost[0] == 0 and cand_cost[1] == 0.0 and dist <= 92.0:
                        return best_box

    return best_box


def _separate_bidirectional_phrases(
    phrases: list[BipartiteLinkingPhrase],
    raw_boxes: dict[str, NodeBoxLayout],
    fixed_obstacles: list[NodeBoxLayout],
) -> set[str]:
    """
    Detect opposing 1:1 phrase pairs (A -> p1 -> B and B -> p2 -> A) and separate
    them symmetrically on opposite sides of the A-B axis so their edges form a clean
    non-crossing lens instead of crossing at the midpoint.
    """
    handled: set[str] = set()
    by_pair: dict[tuple[str, str], BipartiteLinkingPhrase] = {}
    for phrase in phrases:
        if len(phrase.source_ids) == 1 and len(phrase.target_ids) == 1:
            by_pair[(phrase.source_ids[0], phrase.target_ids[0])] = phrase

    for (src_id, tgt_id), p1 in by_pair.items():
        if p1.id in handled or src_id >= tgt_id:
            continue
        p2 = by_pair.get((tgt_id, src_id))
        if p2 is None or p2.id in handled:
            continue
        if not all(nid in raw_boxes for nid in (src_id, tgt_id, p1.id, p2.id)):
            continue

        a_box = raw_boxes[src_id]
        b_box = raw_boxes[tgt_id]
        a_cx, a_cy = a_box.x + a_box.width / 2.0, a_box.y + a_box.height / 2.0
        b_cx, b_cy = b_box.x + b_box.width / 2.0, b_box.y + b_box.height / 2.0
        dx = b_cx - a_cx
        dy = b_cy - a_cy
        dist = max(1.0, math.hypot(dx, dy))
        # Unit normal perpendicular to A -> B
        nx, ny = -dy / dist, dx / dist
        mid_x = (a_cx + b_cx) / 2.0
        mid_y = (a_cy + b_cy) / 2.0

        b1 = raw_boxes[p1.id]
        b2 = raw_boxes[p2.id]
        offset = max(34.0, (b1.height + b2.height) * 0.65)
        for sign, pb in ((1.0, b1), (-1.0, b2)):
            for mult in (1.0, 1.4, 1.8):
                cx = mid_x + nx * offset * sign * mult
                cy = mid_y + ny * offset * sign * mult
                cand = (cx - pb.width / 2.0, cy - pb.height / 2.0, pb.width, pb.height)
                if all(
                    _boxes_clear_2d(cand, (obs.x, obs.y, obs.width, obs.height), 12.0)
                    for obs in fixed_obstacles
                ):
                    raw_boxes[pb.node_id] = NodeBoxLayout(
                        node_id=pb.node_id,
                        kind=pb.kind,
                        x=cand[0],
                        y=cand[1],
                        width=pb.width,
                        height=pb.height,
                        corridor=pb.corridor,
                    )
                    break
        handled.add(p1.id)
        handled.add(p2.id)

    return handled


def _align_one_to_one_phrases_on_rays(
    main_half_rows: dict[int, list[BipartiteLinkingPhrase]],
    raw_boxes: dict[str, NodeBoxLayout],
    concept_map: dict[str, NovakConcept] | None = None,
) -> None:
    """
    Place cross-level 1:1 linking phrases at border-to-border visual midpoints,
    separate bidirectional pairs symmetrically, keep same-level V-dip phrases
    evenly centered below their two nodes, and gently nudge multi-endpoint hubs
    only when balanced clearance is preserved.
    """
    all_main_phrases = [p for plist in main_half_rows.values() for p in plist]
    fixed_obstacles: list[NodeBoxLayout] = [
        box for box in raw_boxes.values() if box.kind != "linking_phrase"
    ]
    bidi_ids = _separate_bidirectional_phrases(all_main_phrases, raw_boxes, fixed_obstacles)

    one_to_one: list[BipartiteLinkingPhrase] = []
    multi_endpoint: list[BipartiteLinkingPhrase] = []

    for phrase in all_main_phrases:
        if phrase.id in bidi_ids:
            if phrase.id in raw_boxes:
                fixed_obstacles.append(raw_boxes[phrase.id])
            continue
        if (
            len(phrase.source_ids) == 1
            and len(phrase.target_ids) == 1
            and phrase.id in raw_boxes
            and phrase.source_ids[0] in raw_boxes
            and phrase.target_ids[0] in raw_boxes
        ):
            src_id = phrase.source_ids[0]
            tgt_id = phrase.target_ids[0]
            is_same_level = (
                concept_map is not None
                and src_id in concept_map
                and tgt_id in concept_map
                and concept_map[src_id].level == concept_map[tgt_id].level
            )
            s_box = raw_boxes[src_id]
            t_box = raw_boxes[tgt_id]
            if not is_same_level and abs((t_box.y + t_box.height / 2.0) - (s_box.y + s_box.height / 2.0)) > 36.0:
                one_to_one.append(phrase)
                continue
        if phrase.id in raw_boxes:
            if len(phrase.source_ids) + len(phrase.target_ids) >= 3:
                multi_endpoint.append(phrase)
            fixed_obstacles.append(raw_boxes[phrase.id])

    # Refine multi-endpoint (1:N / N:1 / M:N) hubs when any fan ray pierces an unrelated box,
    # keeping vertical balance so neither the upper stem nor the shortest lower arrow collapses.
    concept_only_obstacles = [b for b in raw_boxes.values() if b.kind != "linking_phrase"]
    for phrase in multi_endpoint:
        p_box = raw_boxes[phrase.id]
        src_boxes = [raw_boxes[nid] for nid in phrase.source_ids if nid in raw_boxes]
        tgt_boxes = [raw_boxes[nid] for nid in phrase.target_ids if nid in raw_boxes]
        ep_ids = set(phrase.source_ids) | set(phrase.target_ids)
        ep_boxes = [*src_boxes, *tgt_boxes]
        other_phrases = [
            b for b in raw_boxes.values() if b.kind == "linking_phrase" and b.node_id != phrase.id
        ]

        def _hub_stem_penalty(cand_b: NodeBoxLayout) -> float:
            if not src_boxes or not tgt_boxes:
                return 0.0
            min_src_len = min(
                math.hypot(
                    _ray_box_border_point(cand_b, s.x + s.width / 2.0, s.y + s.height / 2.0)[0]
                    - _ray_box_border_point(s, cand_b.x + cand_b.width / 2.0, cand_b.y + cand_b.height / 2.0)[0],
                    _ray_box_border_point(cand_b, s.x + s.width / 2.0, s.y + s.height / 2.0)[1]
                    - _ray_box_border_point(s, cand_b.x + cand_b.width / 2.0, cand_b.y + cand_b.height / 2.0)[1],
                )
                for s in src_boxes
            )
            min_tgt_len = min(
                math.hypot(
                    _ray_box_border_point(t, cand_b.x + cand_b.width / 2.0, cand_b.y + cand_b.height / 2.0)[0]
                    - _ray_box_border_point(cand_b, t.x + t.width / 2.0, t.y + t.height / 2.0)[0],
                    _ray_box_border_point(t, cand_b.x + cand_b.width / 2.0, cand_b.y + cand_b.height / 2.0)[1]
                    - _ray_box_border_point(cand_b, t.x + t.width / 2.0, t.y + t.height / 2.0)[1],
                )
                for t in tgt_boxes
            )
            return round(_segment_balance_penalty(min_src_len, min_tgt_len), 1)

        cur_pierce = _phrase_rays_piercing_count(
            (p_box.x, p_box.y, p_box.width, p_box.height),
            ep_boxes,
            ep_ids,
            phrase.id,
            concept_only_obstacles,
            other_phrases,
        )
        cur_bal = _hub_stem_penalty(p_box)
        if cur_pierce == 0 and cur_bal == 0.0:
            continue
        best_p = p_box
        best_score = (cur_pierce, cur_bal, 0.0)
        for dy in (0.0, -16.0, 16.0, -28.0, 28.0, -40.0, 40.0):
            for dx in (0.0, -36.0, 36.0, -76.0, 76.0, -120.0, 120.0):
                if dx == 0.0 and dy == 0.0:
                    continue
                cand = (p_box.x + dx, p_box.y + dy, p_box.width, p_box.height)
                if not all(
                    _boxes_clear_2d(cand, (obs.x, obs.y, obs.width, obs.height), 12.0)
                    for obs in concept_only_obstacles
                ):
                    continue
                if not all(
                    _boxes_clear_2d(cand, (op.x, op.y, op.width, op.height), 14.0)
                    for op in other_phrases
                ):
                    continue
                cand_box = NodeBoxLayout(
                    node_id=p_box.node_id,
                    kind=p_box.kind,
                    x=cand[0],
                    y=cand[1],
                    width=p_box.width,
                    height=p_box.height,
                    corridor=p_box.corridor,
                )
                sc = (
                    _phrase_rays_piercing_count(
                        cand,
                        ep_boxes,
                        ep_ids,
                        phrase.id,
                        concept_only_obstacles,
                        other_phrases,
                    ),
                    _hub_stem_penalty(cand_box),
                    math.hypot(dx, dy),
                )
                if sc < best_score:
                    best_score = sc
                    best_p = cand_box
        raw_boxes[phrase.id] = best_p

    # Rebuild fixed_obstacles after hub nudges.
    fixed_obstacles = [box for box in raw_boxes.values() if box.kind != "linking_phrase"]
    for phrase in all_main_phrases:
        if phrase not in one_to_one and phrase.id in raw_boxes:
            fixed_obstacles.append(raw_boxes[phrase.id])

    def _mid_x(phrase: BipartiteLinkingPhrase) -> float:
        sb = raw_boxes[phrase.source_ids[0]]
        tb = raw_boxes[phrase.target_ids[0]]
        return (sb.x + sb.width / 2.0 + tb.x + tb.width / 2.0) / 2.0

    one_to_one.sort(key=_mid_x)
    placed_phrases: list[NodeBoxLayout] = []
    for phrase in one_to_one:
        chosen = _pick_collinear_phrase_box(
            raw_boxes[phrase.id],
            raw_boxes[phrase.source_ids[0]],
            raw_boxes[phrase.target_ids[0]],
            fixed_obstacles,
            placed_phrases,
        )
        raw_boxes[phrase.id] = chosen
        placed_phrases.append(chosen)


def _turn_phrase_sides(
    edge: BipartiteEdge,
    boxes: dict[str, NodeBoxLayout],
    phrase_neighbors: dict[str, list[str]],
) -> tuple[HandleSide, HandleSide] | None:
    """For V-dip / arch same-level linking phrases, attach lines to the phrase's left/right sides."""
    src_box = boxes[edge.source]
    tgt_box = boxes[edge.target]
    src_is_phrase = src_box.kind == "linking_phrase"
    tgt_is_phrase = tgt_box.kind == "linking_phrase"
    if src_is_phrase == tgt_is_phrase:
        return None

    phrase_id = edge.source if src_is_phrase else edge.target
    phrase_box = src_box if src_is_phrase else tgt_box
    concept_box = tgt_box if src_is_phrase else src_box
    neighbor_ids = phrase_neighbors.get(phrase_id, [])
    neighbor_boxes = [boxes[nid] for nid in neighbor_ids if nid in boxes and boxes[nid].kind != "linking_phrase"]
    if len(neighbor_boxes) < 2:
        return None

    p_top = phrase_box.y
    p_bottom = phrase_box.y + phrase_box.height
    all_above = all(nb.y + nb.height <= p_top + 8.0 for nb in neighbor_boxes)
    all_below = all(nb.y >= p_bottom - 8.0 for nb in neighbor_boxes)
    if not (all_above or all_below):
        return None

    concept_side: HandleSide = "bottom" if all_above else "top"
    p_cx = phrase_box.x + phrase_box.width / 2.0
    c_cx = concept_box.x + concept_box.width / 2.0
    phrase_side: HandleSide = "left" if c_cx < p_cx else "right"
    if src_is_phrase:
        return phrase_side, concept_side
    return concept_side, phrase_side


def _choose_edge_route(
    edge: BipartiteEdge,
    boxes: dict[str, NodeBoxLayout],
    phrase_neighbors: dict[str, list[str]] | None = None,
) -> EdgeRouteLayout:
    """Pick clean facing or corridor handle sides for a straight bipartite edge."""
    src_box = boxes[edge.source]
    tgt_box = boxes[edge.target]

    src_cx = src_box.x + src_box.width / 2.0
    src_cy = src_box.y + src_box.height / 2.0
    tgt_cx = tgt_box.x + tgt_box.width / 2.0
    tgt_cy = tgt_box.y + tgt_box.height / 2.0

    source_side: HandleSide
    target_side: HandleSide

    turn_sides = (
        _turn_phrase_sides(edge, boxes, phrase_neighbors) if phrase_neighbors is not None else None
    )
    down_gap = tgt_box.y - (src_box.y + src_box.height)
    up_gap = src_box.y - (tgt_box.y + tgt_box.height)
    dx_abs = abs(tgt_cx - src_cx)

    if turn_sides is not None:
        source_side, target_side = turn_sides
    elif tgt_box.corridor in ("left", "right"):
        source_side = tgt_box.corridor
        target_side = "bottom" if src_cy > tgt_cy else "top"
    elif src_box.corridor in ("left", "right"):
        source_side = "top" if tgt_cy < src_cy else "bottom"
        target_side = src_box.corridor
    elif down_gap >= 10.0 and (dx_abs <= 1.0 or down_gap / dx_abs >= 0.08):
        source_side, target_side = "bottom", "top"
    elif up_gap >= 10.0 and (dx_abs <= 1.0 or up_gap / dx_abs >= 0.08):
        source_side, target_side = "top", "bottom"
    elif tgt_cx >= src_cx:
        source_side, target_side = "right", "left"
    else:
        source_side, target_side = "left", "right"

    return EdgeRouteLayout(
        edge_id=edge.id,
        source_side=source_side,
        target_side=target_side,
        source_handle=f"source-{source_side}",
        target_handle=f"target-{target_side}",
    )


def _resolve_corridor_or_pocket(
    phrase: BipartiteLinkingPhrase,
    raw_boxes: dict[str, NodeBoxLayout],
    bipartite_edges: list[BipartiteEdge],
    dims: dict[str, tuple[float, float]],
    main_boxes: list[NodeBoxLayout],
    corridor_pad: float,
    right_y: float | None,
    left_y: float | None,
) -> NodeBoxLayout | None:
    """
    Choose between outer left/right corridor and obstacle-free interior pockets for a
    multi-level upward cross-link phrase by minimizing (piercings, crossings, span).
    Boundary feedback edges (e.g. Seasons c12 -> c3) pick the clean outer corridor,
    while central upward links (e.g. mRNA -> 翻译) pick a compact interior pocket
    instead of slashing across unrelated branches.
    """
    ep_ids = set(phrase.source_ids) | set(phrase.target_ids)
    endpoints = [raw_boxes[cid] for cid in (*phrase.source_ids, *phrase.target_ids) if cid in raw_boxes]
    if not endpoints:
        return None

    box_w, box_h = dims[phrase.id]
    avg_cx = sum(box.x + box.width / 2.0 for box in endpoints) / len(endpoints)
    avg_cy = sum(box.y + box.height / 2.0 for box in endpoints) / len(endpoints)
    main_min_x = min(box.x for box in main_boxes)
    main_max_x = max(box.x + box.width for box in main_boxes)

    def _local_band_bounds(top_y: float, height: float) -> tuple[float, float]:
        band_top = top_y - 36.0
        band_bottom = top_y + height + 36.0
        overlapping = [
            box for box in main_boxes if box.y <= band_bottom and box.y + box.height >= band_top
        ]
        if not overlapping:
            return main_min_x, main_max_x
        return (
            min(box.x for box in overlapping),
            max(box.x + box.width for box in overlapping),
        )

    existing_boxes = list(raw_boxes.values())
    concept_obstacles = [b for b in existing_boxes if b.kind != "linking_phrase"]
    phrase_obstacles = [b for b in existing_boxes if b.kind == "linking_phrase" and b.node_id != phrase.id]

    existing_segments: list[tuple[str, str, tuple[float, float], tuple[float, float]]] = []
    for edge in bipartite_edges:
        if edge.source == phrase.id or edge.target == phrase.id:
            continue
        sb = raw_boxes.get(edge.source)
        tb = raw_boxes.get(edge.target)
        if sb is None or tb is None:
            continue
        existing_segments.append(
            (
                edge.source,
                edge.target,
                (sb.x + sb.width / 2.0, sb.y + sb.height / 2.0),
                (tb.x + tb.width / 2.0, tb.y + tb.height / 2.0),
            )
        )

    candidates: list[tuple[float, float, str]] = []
    # Outer right and left corridor candidates
    ry = right_y if right_y is not None else avg_cy - box_h / 2.0
    _rmin, rmax = _local_band_bounds(ry, box_h)
    candidates.append((rmax + corridor_pad, ry, "right"))

    ly = left_y if left_y is not None else avg_cy - box_h / 2.0
    lmin, _lmax = _local_band_bounds(ly, box_h)
    candidates.append((lmin - corridor_pad - box_w, ly, "left"))

    # Interior local pocket candidates near the midpoint of connected endpoints
    for dx in (0.0, -56.0, 56.0, -112.0, 112.0, -172.0, 172.0):
        for dy in (0.0, -34.0, 34.0, -68.0, 68.0):
            candidates.append((avg_cx + dx - box_w / 2.0, avg_cy + dy - box_h / 2.0, "main"))

    best_box: NodeBoxLayout | None = None
    best_score: tuple[float, float, float] = (float("inf"), float("inf"), float("inf"))

    for cand_x, cand_y, corr in candidates:
        rect = (cand_x, cand_y, box_w, box_h)
        if not all(_boxes_clear_2d(rect, (obs.x, obs.y, obs.width, obs.height), 14.0) for obs in concept_obstacles):
            continue
        if not all(_boxes_clear_2d(rect, (op.x, op.y, op.width, op.height), 16.0) for op in phrase_obstacles):
            continue

        piercings = _phrase_rays_piercing_count(
            rect,
            endpoints,
            ep_ids,
            phrase.id,
            concept_obstacles,
            phrase_obstacles,
        )
        p_pt = (cand_x + box_w / 2.0, cand_y + box_h / 2.0)
        crossings = 0
        total_len = 0.0
        for ep in endpoints:
            ep_pt = (ep.x + ep.width / 2.0, ep.y + ep.height / 2.0)
            total_len += math.hypot(p_pt[0] - ep_pt[0], p_pt[1] - ep_pt[1])
            for s2, t2, q1, q2 in existing_segments:
                if ep.node_id in (s2, t2):
                    continue
                if _segments_intersect(ep_pt, p_pt, q1, q2):
                    crossings += 1

        # Slight tie-break preference for outer corridor when cleanly 0-piercing & 0-crossing
        # on boundary nodes (matching classic CmapTools feedback loops).
        corridor_bonus = -12.0 if corr in ("left", "right") and piercings == 0 and crossings == 0 else 0.0
        score = (float(piercings), float(crossings), total_len + corridor_bonus)
        if score < best_score:
            best_score = score
            best_box = NodeBoxLayout(
                node_id=phrase.id,
                kind="linking_phrase",
                x=cand_x,
                y=cand_y,
                width=box_w,
                height=box_h,
                corridor=corr,
            )

    if best_box is not None:
        return best_box

    # Guaranteed fallback outside right band if every candidate was tightly packed.
    return NodeBoxLayout(
        node_id=phrase.id,
        kind="linking_phrase",
        x=rmax + corridor_pad,
        y=ry,
        width=box_w,
        height=box_h,
        corridor="right",
    )


def _final_overlap_safety_sweep(raw_boxes: dict[str, NodeBoxLayout]) -> None:
    """Guarantee zero 2D bounding-box overlaps across all non-focus backend boxes."""
    ids = [nid for nid in raw_boxes if nid != FOCUS_NODE_ID]
    clearance = 14.0
    for _ in range(4):
        moved = False
        for i, id_a in enumerate(ids):
            for id_b in ids[i + 1 :]:
                a = raw_boxes[id_a]
                b = raw_boxes[id_b]
                ox = min(a.x + a.width, b.x + b.width) - max(a.x, b.x) + clearance
                oy = min(a.y + a.height, b.y + b.height) - max(a.y, b.y) + clearance
                if ox <= 0.0 or oy <= 0.0:
                    continue
                moved = True
                a_cx, b_cx = a.x + a.width / 2.0, b.x + b.width / 2.0
                a_cy, b_cy = a.y + a.height / 2.0, b.y + b.height / 2.0
                if ox <= oy:
                    push = ox / 2.0 + 1.0
                    sign = -1.0 if a_cx <= b_cx else 1.0
                    raw_boxes[id_a] = a.model_copy(update={"x": a.x + sign * push})
                    raw_boxes[id_b] = b.model_copy(update={"x": b.x - sign * push})
                else:
                    push = oy / 2.0 + 1.0
                    sign = -1.0 if a_cy <= b_cy else 1.0
                    raw_boxes[id_a] = a.model_copy(update={"y": a.y + sign * push})
                    raw_boxes[id_b] = b.model_copy(update={"y": b.y - sign * push})
        if not moved:
            break


def compute_novak_layout(
    bipartite: BipartiteConceptMap,
    config: LayoutConfig | None = None,
) -> NovakLayoutResult:
    """
    Compute deterministic top-down Sugiyama layered coordinates for a bipartite map.

    Features:
    - Virtual channel dummy nodes for skip-level downward edges (zero box piercing)
    - Adaptive horizontal density & Novak-style 2-tier leaf staggering for wide rows
    - Multi-pass barycenter + 2-opt crossing & piercing minimization
    - Obstacle-aware 1:1 ray alignment, bidirectional separation, and smart corridor routing
    - Guaranteed zero bounding-box overlap and root-centered focus banner
    """
    cfg = config or LayoutConfig()
    if not bipartite.concepts:
        return NovakLayoutResult()

    concept_map = {concept.id: concept for concept in bipartite.concepts}
    root_id = bipartite.root_concept_id
    dims = _build_node_dimensions(bipartite, root_id)

    horizontal_chains, main_half_rows, corridor_phrases = _classify_phrases(bipartite, concept_map)
    branch_order = _optimize_branch_order(bipartite, concept_map)
    branch_rank = {group: idx for idx, group in enumerate(branch_order)}
    branch_rank["root"] = len(branch_order) // 2

    levels = sorted({concept.level for concept in bipartite.concepts})
    level_index_map = {level: idx for idx, level in enumerate(levels)}

    concepts_by_level: dict[int, list[NovakConcept]] = defaultdict(list)
    for concept in bipartite.concepts:
        concepts_by_level[concept.level].append(concept)

    row_units_by_level: dict[int, list[_RowUnit]] = {}
    for level in levels:
        units = _build_concept_row_units(
            concepts_by_level[level],
            horizontal_chains,
            dims,
            cfg.chain_h_gap,
        )
        units.sort(
            key=lambda unit: (
                branch_rank.get(unit.branch_group, len(branch_order)),
                unit.original_index,
            )
        )
        row_units_by_level[level] = units

    # Adaptive horizontal gap keeps wide concept maps crisp & Novak-proportioned.
    max_real_units = max((len(units) for units in row_units_by_level.values()), default=0)
    if max_real_units >= 9:
        eff_h_gap = min(cfg.concept_h_gap, 30.0)
    elif max_real_units >= 7:
        eff_h_gap = min(cfg.concept_h_gap, 38.0)
    else:
        eff_h_gap = min(cfg.concept_h_gap, 52.0)

    # Build geometric above/below neighbor lookup among main-grid nodes, inserting
    # Sugiyama virtual channel dummy units on skipped intermediate levels so long
    # downward edges carve an open corridor instead of piercing intermediate concepts.
    neighbors_above: dict[str, list[str]] = defaultdict(list)
    neighbors_below: dict[str, list[str]] = defaultdict(list)
    corridor_ids = {phrase.id for phrase in corridor_phrases}
    half_row_of_phrase: dict[str, int] = {
        phrase.id: half_key
        for half_key, phrases in main_half_rows.items()
        for phrase in phrases
    }

    dummy_counter = 0
    for phrase in bipartite.linking_phrases:
        if phrase.id in corridor_ids or phrase.layout_hint == "horizontal_chain":
            continue
        half_key = half_row_of_phrase.get(phrase.id, 0)
        src_levels = [concept_map[cid].level for cid in phrase.source_ids if cid in concept_map]
        tgt_levels = [concept_map[cid].level for cid in phrase.target_ids if cid in concept_map]

        if (
            src_levels
            and tgt_levels
            and max(src_levels) < min(tgt_levels)
            and min(tgt_levels) - max(src_levels) >= 2
        ):
            max_s = max(src_levels)
            min_t = min(tgt_levels)
            skipped_levels = [lvl for lvl in levels if max_s < lvl < min_t]
            if skipped_levels:
                dummy_ids: list[str] = []
                ref_group = concept_map[phrase.source_ids[0]].branch_group
                for s_lvl in skipped_levels:
                    dummy_counter += 1
                    did = f"__dummy_{dummy_counter}"
                    dims[did] = (28.0, 24.0)
                    row_units_by_level[s_lvl].append(
                        _RowUnit(
                            unit_id=did,
                            member_ids=[did],
                            concept_ids=[did],
                            branch_group=ref_group,
                            total_width=28.0,
                            original_index=1000 + dummy_counter,
                            is_dummy=True,
                        )
                    )
                    dummy_ids.append(did)
                # Wire dummy chain between sources -> phrase -> dummies -> targets
                for cid in phrase.source_ids:
                    if cid in concept_map:
                        neighbors_above[phrase.id].append(cid)
                        neighbors_below[cid].append(phrase.id)
                prev_id = phrase.id
                for did in dummy_ids:
                    neighbors_below[prev_id].append(did)
                    neighbors_above[did].append(prev_id)
                    prev_id = did
                for cid in phrase.target_ids:
                    if cid in concept_map:
                        neighbors_below[prev_id].append(cid)
                        neighbors_above[cid].append(prev_id)
                continue

        for endpoint_id in (*phrase.source_ids, *phrase.target_ids):
            concept = concept_map.get(endpoint_id)
            if concept is None:
                continue
            if concept.level <= half_key:
                neighbors_above[phrase.id].append(endpoint_id)
                neighbors_below[endpoint_id].append(phrase.id)
            else:
                neighbors_below[phrase.id].append(endpoint_id)
                neighbors_above[endpoint_id].append(phrase.id)

    # Initial X coordinates per unit and per half-row phrase (centered at 0).
    unit_center_x: dict[str, float] = {}
    member_left_x: dict[str, float] = {}
    phrase_center_x: dict[str, float] = {}

    def _assign_unit_members(level: int, unit_lefts: dict[str, float]) -> None:
        for unit in row_units_by_level[level]:
            cursor_x = unit_lefts[unit.unit_id]
            unit_center_x[unit.unit_id] = cursor_x + unit.total_width / 2.0
            for member_id in unit.member_ids:
                member_left_x[member_id] = cursor_x
                cursor_x += dims[member_id][0] + cfg.chain_h_gap

    def _node_center_x(node_id: str) -> float | None:
        if node_id in member_left_x:
            return member_left_x[node_id] + dims[node_id][0] / 2.0
        if node_id in phrase_center_x:
            return phrase_center_x[node_id]
        return None

    def _snap_half_rows() -> None:
        for half_key in sorted_half_keys:
            phrases = main_half_rows[half_key]
            entries_lp: list[tuple[str, float, float]] = []
            for phrase in phrases:
                ref_xs = [
                    cx
                    for nid in (*phrase.source_ids, *phrase.target_ids)
                    if (cx := _node_center_x(nid)) is not None
                ]
                desired = sum(ref_xs) / len(ref_xs) if ref_xs else phrase_center_x.get(phrase.id, 0.0)
                entries_lp.append((phrase.id, desired, dims[phrase.id][0]))
            entries_lp.sort(key=lambda item: item[1])
            resolved_lp = _resolve_horizontal_overlaps(entries_lp, cfg.phrase_h_gap)
            for pid, left_x in resolved_lp.items():
                phrase_center_x[pid] = left_x + dims[pid][0] / 2.0

    for level in levels:
        units = row_units_by_level[level]
        total_w = sum(unit.total_width for unit in units) + eff_h_gap * max(0, len(units) - 1)
        cursor_x = -total_w / 2.0
        init_lefts: dict[str, float] = {}
        for unit in units:
            init_lefts[unit.unit_id] = cursor_x
            cursor_x += unit.total_width + eff_h_gap
        _assign_unit_members(level, init_lefts)

    sorted_half_keys = sorted(main_half_rows.keys())
    _snap_half_rows()

    def _unit_neighbor_xs(unit: _RowUnit, lookup: dict[str, list[str]]) -> list[float]:
        xs: list[float] = []
        for cid in unit.concept_ids:
            for pid in lookup.get(cid, []):
                if pid in concept_map or pid.startswith("__dummy_"):
                    if (cx := _node_center_x(pid)) is not None:
                        xs.append(cx)
                else:
                    for sid in lookup.get(pid, []):
                        if (cx := _node_center_x(sid)) is not None:
                            xs.append(cx)
        return xs

    # Iterative Sugiyama barycenter ordering + centroid relaxation passes.
    for _pass_idx in range(cfg.relaxation_passes):
        for level in levels[1:]:
            units = row_units_by_level[level]
            scored: list[tuple[float, int, _RowUnit]] = []
            for idx, unit in enumerate(units):
                parent_xs = _unit_neighbor_xs(unit, neighbors_above)
                desired = sum(parent_xs) / len(parent_xs) if parent_xs else unit_center_x[unit.unit_id]
                scored.append((desired, idx, unit))
            scored.sort(key=lambda item: (item[0], item[1]))
            row_units_by_level[level] = [item[2] for item in scored]
            entries = [(item[2].unit_id, item[0], item[2].total_width) for item in scored]
            unit_lefts = _resolve_horizontal_overlaps(entries, eff_h_gap)
            _assign_unit_members(level, unit_lefts)

        for level in reversed(levels[:-1]):
            units = row_units_by_level[level]
            scored_bu: list[tuple[float, int, _RowUnit]] = []
            for idx, unit in enumerate(units):
                child_xs = _unit_neighbor_xs(unit, neighbors_below)
                parent_xs = _unit_neighbor_xs(unit, neighbors_above)
                if child_xs and parent_xs:
                    desired = 0.65 * (sum(child_xs) / len(child_xs)) + 0.35 * (sum(parent_xs) / len(parent_xs))
                elif child_xs:
                    desired = sum(child_xs) / len(child_xs)
                else:
                    desired = unit_center_x[unit.unit_id]
                scored_bu.append((desired, idx, unit))
            scored_bu.sort(key=lambda item: (item[0], item[1]))
            row_units_by_level[level] = [item[2] for item in scored_bu]
            entries_bu = [(item[2].unit_id, item[0], item[2].total_width) for item in scored_bu]
            unit_lefts = _resolve_horizontal_overlaps(entries_bu, eff_h_gap)
            _assign_unit_members(level, unit_lefts)

        _snap_half_rows()

    # Full 2-opt pairwise swap refinement minimizing (piercings, crossings, horizontal span).
    def _place_row_by_order(level: int) -> None:
        units = row_units_by_level[level]
        old_centers = [unit_center_x[unit.unit_id] for unit in units]
        if not old_centers:
            return
        span_center = sum(old_centers) / len(old_centers)
        total_w = sum(unit.total_width for unit in units) + eff_h_gap * max(0, len(units) - 1)
        cursor = span_center - total_w / 2.0
        new_lefts: dict[str, float] = {}
        for unit in units:
            new_lefts[unit.unit_id] = cursor
            cursor += unit.total_width + eff_h_gap
        _assign_unit_members(level, new_lefts)

    def _quick_main_cost() -> tuple[int, int, float]:
        level_y_preview = {level: level_index_map[level] * cfg.concept_row_step for level in levels}
        preview_boxes: dict[str, NodeBoxLayout] = {}
        for level in levels:
            for unit in row_units_by_level[level]:
                if unit.is_dummy:
                    continue
                for member_id in unit.member_ids:
                    box_w, box_h = dims[member_id]
                    preview_boxes[member_id] = NodeBoxLayout(
                        node_id=member_id,
                        kind="concept" if member_id in concept_map else "linking_phrase",
                        x=member_left_x[member_id],
                        y=level_y_preview[level],
                        width=box_w,
                        height=box_h,
                    )
        for half_key in sorted_half_keys:
            upper_idx = level_index_map.get(half_key if half_key in level_y_preview else levels[0], 0)
            mid_y = (upper_idx + 0.5) * cfg.concept_row_step
            for phrase in main_half_rows[half_key]:
                box_w, box_h = dims[phrase.id]
                preview_boxes[phrase.id] = NodeBoxLayout(
                    node_id=phrase.id,
                    kind="linking_phrase",
                    x=phrase_center_x[phrase.id] - box_w / 2.0,
                    y=mid_y,
                    width=box_w,
                    height=box_h,
                )
        main_edges = [
            edge for edge in bipartite.edges if edge.source in preview_boxes and edge.target in preview_boxes
        ]
        piercings = _count_edge_node_piercings(main_edges, preview_boxes, concepts_only=True)
        crossings = _count_edge_crossings(main_edges, preview_boxes)
        h_span = sum(
            abs(
                (preview_boxes[e.source].x + preview_boxes[e.source].width / 2.0)
                - (preview_boxes[e.target].x + preview_boxes[e.target].width / 2.0)
            )
            for e in main_edges
        )
        return (piercings, crossings, round(h_span, 1))

    current_cost = _quick_main_cost()
    for _swap_round in range(4):
        if current_cost[0] == 0 and current_cost[1] == 0:
            break
        improved_any = False
        for level in levels[1:]:
            units = row_units_by_level[level]
            n_u = len(units)
            if n_u < 2:
                continue
            for i in range(n_u):
                for j in range(i + 1, n_u):
                    saved_member_lefts = dict(member_left_x)
                    saved_unit_centers = dict(unit_center_x)
                    saved_phrase_centers = dict(phrase_center_x)

                    units[i], units[j] = units[j], units[i]
                    _place_row_by_order(level)
                    _snap_half_rows()
                    cand_cost = _quick_main_cost()
                    if cand_cost < current_cost:
                        current_cost = cand_cost
                        improved_any = True
                    else:
                        units[i], units[j] = units[j], units[i]
                        member_left_x.clear()
                        member_left_x.update(saved_member_lefts)
                        unit_center_x.clear()
                        unit_center_x.update(saved_unit_centers)
                        phrase_center_x.clear()
                        phrase_center_x.update(saved_phrase_centers)
        if not improved_any:
            break

    # Novak-style ZERO-PIERCING 2-tier trident staggering for overwide rows (level >= 2,
    # >= 7 real concepts, row width > 1050px):
    # Within each parent's sibling cluster of >= 3 consecutive concepts, drop interior
    # pure-leaf nodes (directly beneath the shared parent phrase) to sub-tier 1 while
    # parting their left/right tier-0 siblings by a clean open shaft. Placing same-level
    # linked leaves on tier 1 (bottom sub-tier) keeps their V-dip cross-links unobstructed.
    has_deeper_child: set[str] = set()
    same_level_linked: set[str] = set()
    parent_phrase_of: dict[str, BipartiteLinkingPhrase] = {}
    for phrase in bipartite.linking_phrases:
        src_lvls = [concept_map[c].level for c in phrase.source_ids if c in concept_map]
        tgt_lvls = [concept_map[c].level for c in phrase.target_ids if c in concept_map]
        if not src_lvls or not tgt_lvls:
            continue
        if max(tgt_lvls) > min(src_lvls):
            for cid in phrase.source_ids:
                has_deeper_child.add(cid)
            if len(phrase.source_ids) == 1:
                for cid in phrase.target_ids:
                    if cid not in parent_phrase_of:
                        parent_phrase_of[cid] = phrase
        if min(src_lvls) == max(src_lvls) == min(tgt_lvls) == max(tgt_lvls):
            for cid in (*phrase.source_ids, *phrase.target_ids):
                same_level_linked.add(cid)

    unit_sub_tier: dict[str, int] = {}
    staggered_levels: set[int] = set()
    stagger_y_step = 86.0
    channel_gap_px = 42.0
    shaft_locked_phrases: dict[str, float] = {}

    for level in levels:
        if level < 2:
            continue
        real_units = [u for u in row_units_by_level[level] if not u.is_dummy]
        if len(real_units) < 7:
            continue
        row_min_x = min(member_left_x[u.member_ids[0]] for u in real_units)
        row_max_x = max(member_left_x[u.member_ids[-1]] + dims[u.member_ids[-1]][0] for u in real_units)
        if row_max_x - row_min_x <= 1050.0:
            continue

        # Identify consecutive sibling groups sharing the exact same single parent phrase
        # (and having >= 3 children). Pick the single center pure-leaf child per 3-4 child
        # cluster so the shared parent phrase sits directly over the vertical shaft.
        tier1_ids: set[str] = set()
        cluster_channel_anchor: dict[str, tuple[str, str]] = {}
        idx_u = 0
        while idx_u < len(real_units):
            u = real_units[idx_u]
            cid = u.concept_ids[0] if len(u.concept_ids) == 1 else ""
            p_phrase = parent_phrase_of.get(cid)
            if not cid or p_phrase is None:
                idx_u += 1
                continue
            run_units = [u]
            j_u = idx_u + 1
            while j_u < len(real_units):
                nu = real_units[j_u]
                ncid = nu.concept_ids[0] if len(nu.concept_ids) == 1 else ""
                if ncid and parent_phrase_of.get(ncid) is p_phrase:
                    run_units.append(nu)
                    j_u += 1
                else:
                    break
            if len(run_units) >= 3:
                # Choose center candidate(s): for 3 or 4 siblings pick the middle pure-leaf;
                # for >= 5 pick alternating interior pure-leaves.
                cand_indices = (
                    [len(run_units) // 2]
                    if len(run_units) <= 4
                    else list(range(1, len(run_units) - 1, 2))
                )
                for k in cand_indices:
                    cand_u = run_units[k]
                    ccid = cand_u.concept_ids[0]
                    left_u = run_units[k - 1]
                    right_u = run_units[k + 1]
                    # Avoid placing a tier-1 box directly underneath a tier-0 sibling that
                    # has a same-level cross-link dipping below this row.
                    left_cid = left_u.concept_ids[0] if len(left_u.concept_ids) == 1 else ""
                    right_cid = right_u.concept_ids[0] if len(right_u.concept_ids) == 1 else ""
                    if (
                        ccid not in has_deeper_child
                        and left_u.unit_id not in tier1_ids
                        and right_u.unit_id not in tier1_ids
                        and not (left_cid in same_level_linked and right_cid in same_level_linked)
                    ):
                        tier1_ids.add(cand_u.unit_id)
                        cluster_channel_anchor[cand_u.unit_id] = (left_u.unit_id, right_u.unit_id)
            idx_u = j_u

        if not tier1_ids:
            continue

        staggered_levels.add(level)
        tier0_units = [u for u in real_units if u.unit_id not in tier1_ids]
        tier1_units = [u for u in real_units if u.unit_id in tier1_ids]
        for u in tier0_units:
            unit_sub_tier[u.unit_id] = 0
        for u in tier1_units:
            unit_sub_tier[u.unit_id] = 1

        # Re-pack tier 0 tightly, leaving a crisp `channel_gap_px` open vertical shaft
        # between every (left_u, right_u) pair that frames a tier-1 center leaf.
        channel_after = {left_id for left_id, _right_id in cluster_channel_anchor.values()}
        row_center = (row_min_x + row_max_x) / 2.0
        lefts_t0: list[float] = []
        for idx_t0, u in enumerate(tier0_units):
            desired_cx = row_center + (unit_center_x[u.unit_id] - row_center) * 0.68
            lx = desired_cx - u.total_width / 2.0
            if idx_t0 > 0:
                prev_u = tier0_units[idx_t0 - 1]
                req_gap = max(eff_h_gap, channel_gap_px) if prev_u.unit_id in channel_after else eff_h_gap
                lx = max(lx, lefts_t0[idx_t0 - 1] + prev_u.total_width + req_gap)
            lefts_t0.append(lx)
        if lefts_t0:
            actual_mid = (lefts_t0[0] + lefts_t0[-1] + tier0_units[-1].total_width) / 2.0
            shift_t0 = row_center - actual_mid
            for idx_t0, u in enumerate(tier0_units):
                cursor_x = lefts_t0[idx_t0] + shift_t0
                unit_center_x[u.unit_id] = cursor_x + u.total_width / 2.0
                for member_id in u.member_ids:
                    member_left_x[member_id] = cursor_x
                    cursor_x += dims[member_id][0] + cfg.chain_h_gap

        # Place each tier-1 leaf centered directly in the open vertical shaft between its
        # framing left_u and right_u tier-0 siblings (guaranteeing a straight, zero-piercing shaft!).
        entries_t1: list[tuple[str, float, float]] = []
        for u in tier1_units:
            l_uid, r_uid = cluster_channel_anchor[u.unit_id]
            l_right = member_left_x[l_uid] + dims[l_uid][0]
            r_left = member_left_x[r_uid]
            shaft_cx = (l_right + r_left) / 2.0
            entries_t1.append((u.unit_id, shaft_cx, u.total_width))
        resolved_t1 = _resolve_horizontal_overlaps(entries_t1, 32.0)
        for u in tier1_units:
            cursor_x = resolved_t1[u.unit_id]
            unit_center_x[u.unit_id] = cursor_x + u.total_width / 2.0
            for member_id in u.member_ids:
                member_left_x[member_id] = cursor_x
                cursor_x += dims[member_id][0] + cfg.chain_h_gap

        # Lock the shared parent phrase center X directly over the open shaft!
        for u in tier1_units:
            p_phrase = parent_phrase_of.get(u.concept_ids[0])
            if p_phrase is not None:
                l_uid, r_uid = cluster_channel_anchor[u.unit_id]
                shaft_cx = (member_left_x[l_uid] + dims[l_uid][0] + member_left_x[r_uid]) / 2.0
                shaft_locked_phrases[p_phrase.id] = shaft_cx

    if staggered_levels:
        # Re-center upper rows gently above compacted wide rows and preserve shaft locks.
        for level in reversed(levels):
            if level in staggered_levels:
                continue
            real_units = [u for u in row_units_by_level[level] if not u.is_dummy]
            if not real_units:
                continue
            entries_u: list[tuple[str, float, float]] = []
            for u in real_units:
                child_xs = _unit_neighbor_xs(u, neighbors_below)
                desired = sum(child_xs) / len(child_xs) if child_xs else unit_center_x[u.unit_id]
                entries_u.append((u.unit_id, desired, u.total_width))
            entries_u.sort(key=lambda item: item[1])
            resolved_u = _resolve_horizontal_overlaps(entries_u, eff_h_gap)
            for u in real_units:
                cursor_x = resolved_u[u.unit_id]
                unit_center_x[u.unit_id] = cursor_x + u.total_width / 2.0
                for member_id in u.member_ids:
                    member_left_x[member_id] = cursor_x
                    cursor_x += dims[member_id][0] + cfg.chain_h_gap
        _snap_half_rows()
        for pid, locked_cx in shaft_locked_phrases.items():
            phrase_center_x[pid] = locked_cx

    # Gentle organic vertical staggering per unit so nodes look naturally staggered
    # (错落有致) rather than lined up on a rigid horizontal ruler, while keeping strict
    # top-down hierarchy separation between consecutive levels.
    organic_y_offsets = (
        _compute_organic_unit_y_offsets(
            levels,
            row_units_by_level,
            staggered_levels,
            cfg.organic_stagger_max_px,
        )
        if cfg.enable_organic_stagger
        else {}
    )

    # Vertical coordinate assignment: reserve each level's organic vertical band height
    # plus generous inter-level breathing room so EVERY linking phrase sits evenly centered
    # between its own connected nodes with visible stems on both ends.
    eff_row_step = cfg.concept_row_step + (16.0 if len(levels) <= 4 else 0.0)
    wide_fan_half_rows: set[int] = set()
    for half_key, phrases in main_half_rows.items():
        for phrase in phrases:
            if len(phrase.target_ids) >= 3:
                txs = [member_left_x[tid] for tid in phrase.target_ids if tid in member_left_x]
                if txs and (max(txs) - min(txs)) >= 520.0:
                    wide_fan_half_rows.add(half_key)

    focus_w, focus_h = dims[FOCUS_NODE_ID]
    root_y = cfg.top_margin + focus_h + cfg.focus_to_root_gap
    level_y: dict[int, float] = {}
    level_band_bottom: dict[int, float] = {}
    cursor_y = root_y
    for level in levels:
        level_y[level] = cursor_y
        row_concept_height = max(dims[c.id][1] for c in concepts_by_level[level])
        level_max_organic = max(
            (organic_y_offsets.get(u.unit_id, 0.0) for u in row_units_by_level[level] if not u.is_dummy),
            default=0.0,
        )
        extra_h = (stagger_y_step + level_max_organic) if level in staggered_levels else level_max_organic
        level_band_bottom[level] = cursor_y + row_concept_height + extra_h
        wide_extra = 22.0 if level in wide_fan_half_rows else 0.0
        min_inter_gap = 88.0 if cfg.enable_organic_stagger else 96.0
        cursor_y = (
            level_band_bottom[level]
            + max(min_inter_gap, eff_row_step - row_concept_height - level_max_organic * 0.45)
            + wide_extra
        )

    raw_boxes: dict[str, NodeBoxLayout] = {}

    for level in levels:
        row_top = level_y[level]
        row_concept_height = max(dims[c.id][1] for c in concepts_by_level[level])
        for unit in row_units_by_level[level]:
            if unit.is_dummy:
                continue
            sub_y_offset = stagger_y_step if unit_sub_tier.get(unit.unit_id, 0) == 1 else 0.0
            org_y_offset = organic_y_offsets.get(unit.unit_id, 0.0)
            row_mid_y = row_top + sub_y_offset + org_y_offset + row_concept_height / 2.0
            for member_id in unit.member_ids:
                box_w, box_h = dims[member_id]
                kind = "concept" if member_id in concept_map else "linking_phrase"
                raw_boxes[member_id] = NodeBoxLayout(
                    node_id=member_id,
                    kind=kind,
                    x=member_left_x[member_id],
                    y=row_mid_y - box_h / 2.0,
                    width=box_w,
                    height=box_h,
                    corridor="main",
                )

    # Place each main-grid linking phrase using its OWN connected endpoints' actual
    # staggered Y coordinates (not a single global row midpoint!) so neither the upper
    # line nor the lower arrow ever collapses into a tiny barely-visible stub.
    for half_key in sorted_half_keys:
        upper_level = half_key if half_key in level_y else levels[0]
        upper_idx = level_index_map.get(upper_level, 0)
        next_idx = min(len(levels) - 1, upper_idx + 1)
        upper_bottom = level_band_bottom[levels[upper_idx]]
        lower_y = level_y[levels[next_idx]]
        fallback_mid_y = (
            (upper_bottom + lower_y) / 2.0 if lower_y > upper_bottom else upper_bottom + 44.0
        )

        for phrase in main_half_rows[half_key]:
            box_w, box_h = dims[phrase.id]
            src_boxes = [raw_boxes[cid] for cid in phrase.source_ids if cid in raw_boxes]
            tgt_boxes = [raw_boxes[cid] for cid in phrase.target_ids if cid in raw_boxes]
            ep_boxes = [*src_boxes, *tgt_boxes]

            src_lvls = [concept_map[cid].level for cid in phrase.source_ids if cid in concept_map]
            tgt_lvls = [concept_map[cid].level for cid in phrase.target_ids if cid in concept_map]
            is_same_level_link = (
                bool(src_lvls)
                and bool(tgt_lvls)
                and min(src_lvls) == max(src_lvls) == min(tgt_lvls) == max(tgt_lvls)
            )

            cx = phrase_center_x[phrase.id]
            cy = fallback_mid_y

            if src_boxes and tgt_boxes:
                if is_same_level_link:
                    # V-dip phrase centered horizontally between its two endpoints and comfortably
                    # below the lower of the two boxes so both V legs are clearly visible.
                    cx = sum(b.x + b.width / 2.0 for b in ep_boxes) / len(ep_boxes)
                    max_ep_bottom = max(b.y + b.height for b in ep_boxes)
                    cy = max_ep_bottom + 36.0 + box_h / 2.0
                else:
                    src_max_bottom = max(b.y + b.height for b in src_boxes)
                    src_mean_bottom = sum(b.y + b.height for b in src_boxes) / len(src_boxes)
                    tgt_min_top = min(b.y for b in tgt_boxes)
                    tgt_mean_top = sum(b.y for b in tgt_boxes) / len(tgt_boxes)
                    tgt_max_bottom = max(b.y + b.height for b in tgt_boxes)
                    src_min_top = min(b.y for b in src_boxes)

                    if src_max_bottom < tgt_min_top:
                        # Standard downward 1:1, 1:N, N:1, M:N proposition:
                        # Anchor strictly between the closest borders (with a slight pull toward
                        # the average target/source) so BOTH top stem and shortest bottom arrow
                        # stay visually balanced and >= 24px whenever space permits!
                        if len(src_boxes) == 1 and len(tgt_boxes) >= 2:
                            upper_y = src_max_bottom
                            lower_y_eff = 0.65 * tgt_min_top + 0.35 * tgt_mean_top
                            cy = (upper_y + lower_y_eff) / 2.0
                            min_cy = upper_y + box_h / 2.0 + 26.0
                            max_cy = tgt_min_top - box_h / 2.0 - 26.0
                            if min_cy <= max_cy:
                                cy = max(min_cy, min(max_cy, cy))
                            else:
                                cy = (upper_y + tgt_min_top) / 2.0
                            if phrase.id not in shaft_locked_phrases:
                                s_cx = src_boxes[0].x + src_boxes[0].width / 2.0
                                t_mean_cx = sum(b.x + b.width / 2.0 for b in tgt_boxes) / len(tgt_boxes)
                                cx = 0.42 * s_cx + 0.58 * t_mean_cx
                        elif len(src_boxes) >= 2 and len(tgt_boxes) == 1:
                            upper_y_eff = 0.65 * src_max_bottom + 0.35 * src_mean_bottom
                            lower_y_eff = tgt_min_top
                            cy = (upper_y_eff + lower_y_eff) / 2.0
                            min_cy = src_max_bottom + box_h / 2.0 + 26.0
                            max_cy = lower_y_eff - box_h / 2.0 - 26.0
                            if min_cy <= max_cy:
                                cy = max(min_cy, min(max_cy, cy))
                            else:
                                cy = (src_max_bottom + lower_y_eff) / 2.0
                            t_cx = tgt_boxes[0].x + tgt_boxes[0].width / 2.0
                            s_mean_cx = sum(b.x + b.width / 2.0 for b in src_boxes) / len(src_boxes)
                            cx = 0.58 * s_mean_cx + 0.42 * t_cx
                        else:
                            # 1:1 or M:N exact border-to-border vertical midpoint
                            cy = (src_max_bottom + tgt_min_top) / 2.0
                            cx = sum(b.x + b.width / 2.0 for b in ep_boxes) / len(ep_boxes)
                    elif tgt_max_bottom < src_min_top:
                        # Short 1-level upward cross-link: exact border-to-border vertical midpoint
                        cy = (tgt_max_bottom + src_min_top) / 2.0
                        cx = sum(b.x + b.width / 2.0 for b in ep_boxes) / len(ep_boxes)
                    else:
                        cy = sum(b.y + b.height / 2.0 for b in ep_boxes) / len(ep_boxes)
                        cx = sum(b.x + b.width / 2.0 for b in ep_boxes) / len(ep_boxes)

            raw_boxes[phrase.id] = NodeBoxLayout(
                node_id=phrase.id,
                kind="linking_phrase",
                x=cx - box_w / 2.0,
                y=cy - box_h / 2.0,
                width=box_w,
                height=box_h,
                corridor="main",
            )

    # Center Focus Question banner over Level-0 root (re-verified again after final sweep).
    def _place_focus_over_root() -> None:
        if root_id and root_id in raw_boxes:
            root_box = raw_boxes[root_id]
            focus_cx = root_box.x + root_box.width / 2.0
            focus_top = min(cfg.top_margin, root_box.y - focus_h - cfg.focus_to_root_gap)
        else:
            non_focus = [box for nid, box in raw_boxes.items() if nid != FOCUS_NODE_ID]
            all_centers = [box.x + box.width / 2.0 for box in non_focus]
            focus_cx = sum(all_centers) / len(all_centers) if all_centers else 0.0
            focus_top = cfg.top_margin
        raw_boxes[FOCUS_NODE_ID] = NodeBoxLayout(
            node_id=FOCUS_NODE_ID,
            kind="focus_question",
            x=focus_cx - focus_w / 2.0,
            y=focus_top,
            width=focus_w,
            height=focus_h,
            corridor="main",
        )

    _place_focus_over_root()

    # Align cross-level 1:1 linking phrases onto obstacle-free border-midpoint rays,
    # separate bidirectional pairs, and gently refine multi-endpoint hubs.
    _align_one_to_one_phrases_on_rays(main_half_rows, raw_boxes, concept_map)

    # Smart routing for multi-level upward cross-links: evaluate outer left/right corridors
    # vs obstacle-free interior pockets so boundary loops use outer corridors while central
    # links stay compact without slashing across unrelated branches.
    main_boxes = [box for nid, box in raw_boxes.items() if nid != FOCUS_NODE_ID]
    corridor_pad = cfg.corridor_h_gap * 0.7

    left_seeds: list[tuple[str, float, float]] = []
    right_seeds: list[tuple[str, float, float]] = []
    main_mid_x = (
        (min(b.x for b in main_boxes) + max(b.x + b.width for b in main_boxes)) / 2.0
        if main_boxes
        else 0.0
    )
    for phrase in corridor_phrases:
        endpoints = [raw_boxes[cid] for cid in (*phrase.source_ids, *phrase.target_ids) if cid in raw_boxes]
        if not endpoints:
            continue
        avg_cx = sum(box.x + box.width / 2.0 for box in endpoints) / len(endpoints)
        avg_cy = sum(box.y + box.height / 2.0 for box in endpoints) / len(endpoints)
        _pw, ph = dims[phrase.id]
        if avg_cx >= main_mid_x:
            right_seeds.append((phrase.id, avg_cy, ph))
        else:
            left_seeds.append((phrase.id, avg_cy, ph))

    right_tops = _resolve_vertical_overlaps(right_seeds, cfg.corridor_v_gap)
    left_tops = _resolve_vertical_overlaps(left_seeds, cfg.corridor_v_gap)

    for phrase in corridor_phrases:
        chosen = _resolve_corridor_or_pocket(
            phrase,
            raw_boxes,
            bipartite.edges,
            dims,
            main_boxes,
            corridor_pad,
            right_tops.get(phrase.id),
            left_tops.get(phrase.id),
        )
        if chosen is not None:
            raw_boxes[phrase.id] = chosen

    # Final 2D non-overlap guarantee & root-centered focus banner lock.
    _final_overlap_safety_sweep(raw_boxes)
    _place_focus_over_root()

    # Shift coordinates into positive canvas space with clean left & top margins.
    global_min_x = min(box.x for box in raw_boxes.values())
    global_min_y = min(box.y for box in raw_boxes.values())
    shift_x = cfg.left_margin - global_min_x
    shift_y = cfg.top_margin - global_min_y if global_min_y < cfg.top_margin else 0.0
    final_boxes: dict[str, NodeBoxLayout] = {}
    for node_id, box in raw_boxes.items():
        final_boxes[node_id] = NodeBoxLayout(
            node_id=box.node_id,
            kind=box.kind,
            x=round(box.x + shift_x, 1),
            y=round(box.y + shift_y, 1),
            width=box.width,
            height=box.height,
            corridor=box.corridor,
        )

    phrase_neighbors: dict[str, list[str]] = {
        phrase.id: [*phrase.source_ids, *phrase.target_ids]
        for phrase in bipartite.linking_phrases
    }
    edge_routes: dict[str, EdgeRouteLayout] = {}
    for edge in bipartite.edges:
        if edge.source in final_boxes and edge.target in final_boxes:
            edge_routes[edge.id] = _choose_edge_route(edge, final_boxes, phrase_neighbors)

    crossings = _count_edge_crossings(bipartite.edges, final_boxes)
    canvas_width = max(box.x + box.width for box in final_boxes.values()) + cfg.left_margin
    canvas_height = max(box.y + box.height for box in final_boxes.values()) + cfg.top_margin * 2.0

    return NovakLayoutResult(
        nodes=final_boxes,
        edges=edge_routes,
        branch_order=branch_order,
        crossing_count=crossings,
        canvas_width=round(canvas_width, 1),
        canvas_height=round(canvas_height, 1),
    )
