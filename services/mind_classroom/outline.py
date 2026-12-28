"""Extract mind-map outline (topic + first-level branches) from diagram spec JSON."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from services.diagram.mindmap_identity import as_live_mindmap_node_id, migrate_mindmap_diagram_payload
from services.diagram.thinking_map_identity import migrate_thinking_map_diagram_payload
from services.diagram.thinking_map_patterns import (
    is_any_thinking_map_leftover_id,
    is_thinking_map_diagram_type,
    normalize_diagram_type,
    topic_node_id_for,
)
from services.diagram.mindmap_location import mindmap_node_side
from services.diagram.mindmap_outline_order import (
    node_coord,
    sort_child_ids_by_y,
    sort_topic_branch_ids_clockwise,
)


class ClassroomJobRejected(ValueError):
    """The diagram cannot be taught. Fail the job without a traceback."""


@dataclass
class MindMapBranchOutline:
    """One first-level branch and its immediate children texts."""

    id: Optional[str]
    text: str
    children: list[str] = field(default_factory=list)


@dataclass
class MindMapOutline:
    """Normalized mind-map structure for lesson planning."""

    topic: str
    branches: list[MindMapBranchOutline] = field(default_factory=list)
    diagram_type: str = "mind_map"

    def to_planner_payload(self) -> dict[str, Any]:
        """JSON-serializable outline for the lesson planner LLM."""
        return {
            "topic": self.topic,
            "branch_order": "clockwise",
            "branches": [
                {
                    "id": branch.id,
                    "text": branch.text,
                    "children": list(branch.children),
                }
                for branch in self.branches
            ],
        }


def clean_node_text(value: Any) -> str:
    """Strip a node title/label to a non-empty string when possible."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return str(value).strip()


def _clean_text(value: Any) -> str:
    return clean_node_text(value)


def canvas_place_code(
    node_id: str,
    by_id: dict[str, dict[str, Any]],
    topic_id: str,
    sibling_ids: list[str],
) -> str:
    """Canvas quadrant for tutor pointing: center / left|right[_top|_mid|_bottom]."""
    if node_id == topic_id:
        return "center"
    topic = by_id.get(topic_id) or {}
    node = by_id.get(node_id) or {}
    topic_x = node_coord(topic, "x")
    node_x = node_coord(node, "x")
    if node_x is not None and topic_x is not None:
        side = "right" if node_x >= topic_x else "left"
    elif mindmap_node_side(node_id, nodes=list(by_id.values()), node=by_id.get(node_id)) == "right":
        side = "right"
    elif mindmap_node_side(node_id, nodes=list(by_id.values()), node=by_id.get(node_id)) == "left":
        side = "left"
    else:
        return "center"
    same_side = [sibling for sibling in sibling_ids if _same_canvas_side(sibling, side, by_id, topic_id)]
    if node_id not in same_side:
        same_side.append(node_id)
    has_y = any(node_coord(by_id.get(sibling) or {}, "y") is not None for sibling in same_side)
    if len(same_side) <= 1 or not has_y:
        return side
    ordered = sort_child_ids_by_y(same_side, by_id)
    if node_id == ordered[0]:
        return f"{side}_top"
    if node_id == ordered[-1]:
        return f"{side}_bottom"
    return f"{side}_mid"


def _same_canvas_side(
    node_id: str,
    side: str,
    by_id: dict[str, dict[str, Any]],
    topic_id: str,
) -> bool:
    topic = by_id.get(topic_id) or {}
    node = by_id.get(node_id) or {}
    topic_x = node_coord(topic, "x")
    node_x = node_coord(node, "x")
    if node_x is not None and topic_x is not None:
        actual = "right" if node_x >= topic_x else "left"
        return actual == side
    resolved = mindmap_node_side(node_id, nodes=list(by_id.values()), node=by_id.get(node_id))
    if resolved:
        return resolved == side
    return False


def _child_texts(node: dict[str, Any]) -> list[str]:
    kids = node.get("children")
    if not isinstance(kids, list):
        kids = node.get("branches")
    if not isinstance(kids, list):
        return []
    texts: list[str] = []
    for kid in kids:
        if isinstance(kid, str):
            text = kid.strip()
            if text:
                texts.append(text)
            continue
        if not isinstance(kid, dict):
            continue
        text = _clean_text(kid.get("text") or kid.get("label") or kid.get("topic"))
        if text:
            texts.append(text)
    return texts


def _branch_from_item(item: Any) -> Optional[MindMapBranchOutline]:
    if isinstance(item, str):
        text = item.strip()
        if not text:
            return None
        return MindMapBranchOutline(id=None, text=text)
    if not isinstance(item, dict):
        return None
    text = _clean_text(item.get("text") or item.get("label") or item.get("topic"))
    if not text:
        return None
    raw_id = item.get("uid") or item.get("id")
    text_id = raw_id.strip() if isinstance(raw_id, str) else ""
    if text_id and is_any_thinking_map_leftover_id(text_id):
        node_id = None
    else:
        node_id = as_live_mindmap_node_id(text_id or None)
    return MindMapBranchOutline(
        id=node_id,
        text=text,
        children=_child_texts(item),
    )


def _branches_from_hierarchical(spec: dict[str, Any]) -> list[MindMapBranchOutline]:
    raw_branches: list[Any] = []
    if isinstance(spec.get("children"), list):
        raw_branches = spec["children"]
    elif isinstance(spec.get("branches"), list):
        raw_branches = spec["branches"]
    else:
        left = spec.get("leftBranches") or spec.get("left") or []
        right = spec.get("rightBranches") or spec.get("right") or []
        # Clockwise = right top→bottom, then left bottom→top.
        if isinstance(right, list):
            raw_branches.extend(right)
        if isinstance(left, list):
            raw_branches.extend(list(reversed(left)))

    branches: list[MindMapBranchOutline] = []
    for item in raw_branches:
        branch = _branch_from_item(item)
        if branch is not None:
            branches.append(branch)
    return branches


def _node_data(node: dict[str, Any]) -> dict[str, Any]:
    data = node.get("data")
    return data if isinstance(data, dict) else {}


def _is_linking_phrase_node(node: dict[str, Any]) -> bool:
    node_type = str(node.get("type") or "").strip()
    return node_type == "linking_phrase" or _node_data(node).get("novakRole") == "linking_phrase"


def _is_focus_question_node(node_id: str, node: dict[str, Any]) -> bool:
    node_type = str(node.get("type") or "").strip().lower()
    return (
        node_id in {"topic", "focus-question"}
        or node_type in {"topic", "center"}
        or _node_data(node).get("novakRole") == "focus_question"
    )


def _index_nodes(spec: dict[str, Any]) -> dict[str, dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    nodes = spec.get("nodes")
    if not isinstance(nodes, list):
        return by_id
    for node in nodes:
        if not isinstance(node, dict):
            continue
        node_id = node.get("id")
        if isinstance(node_id, str) and node_id:
            by_id[node_id] = node
    return by_id


def _children_map(by_id: dict[str, dict[str, Any]], connections: Any) -> dict[str, list[str]]:
    children_map: dict[str, list[str]] = {node_id: [] for node_id in by_id}
    if not isinstance(connections, list):
        return children_map
    for conn in connections:
        if not isinstance(conn, dict):
            continue
        source = conn.get("source")
        target = conn.get("target")
        if isinstance(source, str) and isinstance(target, str):
            if source in children_map and target in by_id:
                children_map[source].append(target)
    return children_map


def _proposition_targets(
    start_id: str,
    children_map: dict[str, list[str]],
    by_id: dict[str, dict[str, Any]],
) -> list[str]:
    """Concept ids one hop away, walking through linking-phrase nodes."""
    targets: list[str] = []
    for child_id in children_map.get(start_id, []):
        child = by_id.get(child_id)
        if child is None:
            continue
        hop_ids = children_map.get(child_id, []) if _is_linking_phrase_node(child) else [child_id]
        for hop_id in hop_ids:
            hop = by_id.get(hop_id)
            if hop is None or _is_linking_phrase_node(hop) or _is_focus_question_node(hop_id, hop):
                continue
            if hop_id not in targets:
                targets.append(hop_id)
    return targets


def _concept_map_branches_from_nodes(
    spec: dict[str, Any],
) -> tuple[str, list[MindMapBranchOutline]]:
    """Build classroom branches from a Novak or legacy concept-map persist spec."""
    by_id = _index_nodes(spec)
    if not by_id:
        return "", []
    children_map = _children_map(by_id, spec.get("connections"))

    topic_id = ""
    topic_text = _clean_text(spec.get("focus_question") or spec.get("topic"))
    for node_id, node in by_id.items():
        if _is_focus_question_node(node_id, node):
            topic_id = node_id
            if not topic_text:
                topic_text = _clean_text(node.get("text") or node.get("label"))
            break

    root_id = next(
        (node_id for node_id, node in by_id.items() if _node_data(node).get("novakRole") == "root"),
        "",
    )
    branch_ids = _proposition_targets(topic_id, children_map, by_id) if topic_id else []
    if not branch_ids and root_id:
        branch_ids = _proposition_targets(root_id, children_map, by_id)
    if not branch_ids:
        branch_ids = [
            node_id
            for node_id, node in by_id.items()
            if not _is_focus_question_node(node_id, node) and not _is_linking_phrase_node(node)
        ]

    ordered_ids = sort_topic_branch_ids_clockwise(branch_ids, by_id, topic_id or root_id)
    branches: list[MindMapBranchOutline] = []
    for child_id in ordered_ids:
        node = by_id.get(child_id)
        if node is None:
            continue
        text = _clean_text(node.get("text") or node.get("label"))
        if not text:
            continue
        grandchild_ids = sort_child_ids_by_y(_proposition_targets(child_id, children_map, by_id), by_id)
        grandchild_texts = []
        for grandchild_id in grandchild_ids:
            grandchild = by_id.get(grandchild_id)
            if grandchild is None:
                continue
            grandchild_text = _clean_text(grandchild.get("text") or grandchild.get("label"))
            if grandchild_text:
                grandchild_texts.append(grandchild_text)
        branches.append(MindMapBranchOutline(id=child_id, text=text, children=grandchild_texts))
    return topic_text, branches


def _branches_from_nodes(spec: dict[str, Any]) -> tuple[str, list[MindMapBranchOutline]]:
    nodes = spec.get("nodes")
    connections = spec.get("connections")
    if not isinstance(nodes, list) or not nodes:
        return "", []

    by_id: dict[str, dict[str, Any]] = {}
    for node in nodes:
        if not isinstance(node, dict):
            continue
        node_id = node.get("id")
        if isinstance(node_id, str) and node_id:
            by_id[node_id] = node

    children_map: dict[str, list[str]] = {node_id: [] for node_id in by_id}
    if isinstance(connections, list):
        for conn in connections:
            if not isinstance(conn, dict):
                continue
            source = conn.get("source")
            target = conn.get("target")
            if isinstance(source, str) and isinstance(target, str):
                if source in children_map and target in by_id:
                    children_map[source].append(target)

    topic_id = None
    topic_text = ""
    for node_id, node in by_id.items():
        node_type = str(node.get("type") or "").lower()
        reserved = topic_node_id_for(str(spec.get("type") or spec.get("diagram_type") or ""))
        if node_type in {"topic", "center", "whole", "event"} or node_id in {
            "topic",
            "focus-question",
            reserved,
            "flow-topic",
            "tree-topic",
            "brace-whole",
            "event",
            "left-topic",
        }:
            topic_id = node_id
            topic_text = _clean_text(node.get("text") or node.get("label"))
            break
    if topic_id is None:
        # Fallback: first node
        topic_id = next(iter(by_id))
        topic_text = _clean_text(by_id[topic_id].get("text") or by_id[topic_id].get("label"))

    raw_child_ids = list(children_map.get(topic_id or "", []))
    ordered_ids = sort_topic_branch_ids_clockwise(raw_child_ids, by_id, topic_id)

    branches: list[MindMapBranchOutline] = []
    for child_id in ordered_ids:
        node = by_id.get(child_id)
        if not node:
            continue
        text = _clean_text(node.get("text") or node.get("label"))
        if not text:
            continue
        grandchild_ids = sort_child_ids_by_y(list(children_map.get(child_id, [])), by_id)
        grandchild_texts = []
        for gid in grandchild_ids:
            gnode = by_id.get(gid)
            if not gnode:
                continue
            gtext = _clean_text(gnode.get("text") or gnode.get("label"))
            if gtext:
                grandchild_texts.append(gtext)
        branches.append(MindMapBranchOutline(id=child_id, text=text, children=grandchild_texts))
    return topic_text, branches


def is_mindmap_type(diagram_type: Optional[str]) -> bool:
    """Return True for mind-map diagram type slugs."""
    slug = (diagram_type or "").strip().lower().replace("-", "_")
    return slug in {"mindmap", "mind_map"}


def extract_mindmap_outline(
    spec: Any,
    *,
    diagram_type: Optional[str] = None,
    fallback_title: str = "",
) -> MindMapOutline:
    """
    Normalize a saved diagram ``spec`` into topic + first-level branches.

    Supports hierarchical ``topic``/``children`` and flat ``nodes``/``connections``.
    Branch list is clockwise (right top→bottom, then left bottom→top).
    """
    if not isinstance(spec, dict):
        raise ValueError("Diagram spec must be a JSON object")

    type_hint = diagram_type or spec.get("type") or spec.get("diagramType")
    if type_hint and not is_mindmap_type(str(type_hint)):
        # Still try hierarchical extract; reject clearly non-mindmap later in API.
        pass

    working = dict(spec)
    slug = normalize_diagram_type(str(type_hint or ""))
    if isinstance(working.get("nodes"), list):
        if is_thinking_map_diagram_type(slug):
            migrate_thinking_map_diagram_payload(working, slug)
        elif slug != "concept_map":
            migrate_mindmap_diagram_payload(working)

    topic = _clean_text(working.get("topic") or working.get("title") or working.get("centralTopic"))
    if slug == "concept_map":
        topic = _clean_text(working.get("focus_question")) or topic
    branches = _branches_from_hierarchical(working)

    # Prefer nodes/connections when present — includes positions for clockwise order.
    if isinstance(working.get("nodes"), list):
        if slug == "concept_map":
            node_topic, node_branches = _concept_map_branches_from_nodes(working)
        else:
            node_topic, node_branches = _branches_from_nodes(working)
        if node_branches:
            branches = node_branches
            if not topic:
                topic = node_topic
        elif not topic:
            topic = node_topic

    if not topic:
        topic = _clean_text(fallback_title) or "未命名主题"
    if not branches and (is_thinking_map_diagram_type(slug) or slug == "concept_map"):
        reserved = {
            topic_node_id_for(slug),
            "topic",
            "focus-question",
            "outer-boundary",
            "dimension-label",
            "right-topic",
        }
        nodes = working.get("nodes")
        if isinstance(nodes, list):
            for node in nodes:
                if not isinstance(node, dict):
                    continue
                node_id = str(node.get("id") or "").strip()
                node_type = str(node.get("type") or "").strip()
                data = node.get("data")
                novak_role = data.get("novakRole") if isinstance(data, dict) else None
                if (
                    not node_id
                    or node_id in reserved
                    or node_type == "linking_phrase"
                    or novak_role in {"linking_phrase", "focus_question"}
                ):
                    continue
                text = _clean_text(node.get("text") or node.get("label"))
                if text:
                    branches.append(MindMapBranchOutline(id=node_id, text=text))
    if not branches:
        raise ClassroomJobRejected("Mind map has no first-level branches to teach from")

    return MindMapOutline(
        topic=topic,
        branches=branches,
        diagram_type=slug or "mind_map",
    )
