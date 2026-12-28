"""Convert leftover concept-map templates into the Novak persist spec.

Teammate generation emits ``{type, focus_question, nodes, connections}`` with
linking-phrase nodes. Older prompt, vision, and homework paths still produce
``{topic, concepts, relationships}``. This module compiles those templates
through the same Novak layout pipeline.
"""

from __future__ import annotations

from typing import Any

from agents.novak_concept_map.layout_engine import FOCUS_NODE_ID
from agents.novak_concept_map.mindgraph_adapter import (
    FOCUS_BANNER_STYLE,
    compile_novak_ir_to_mindgraph_spec,
)
from agents.novak_concept_map.schema import NovakConcept, NovakGraphIR, NovakProposition

_DEFAULT_LINK = "关联"


def is_concept_map_persist_spec(spec: dict[str, Any]) -> bool:
    """True when the spec already carries canvas nodes."""
    nodes = spec.get("nodes")
    return isinstance(nodes, list) and len(nodes) > 0


def _clean(value: Any) -> str:
    return " ".join(str(value or "").strip().split())


def _focus_banner(focus_question: str, language: str) -> str:
    stripped = focus_question.strip()
    prefix = "焦点问题：" if language.lower().startswith("zh") else "Focus question: "
    if stripped.startswith(prefix) or stripped.startswith("Focus question:"):
        return stripped
    return f"{prefix}{stripped}"


def blank_novak_concept_map_spec(
    focus_question: str,
    *,
    language: str = "zh",
) -> dict[str, Any]:
    """Minimal persist canvas: a focus-question banner and no concepts yet."""
    focus = _clean(focus_question) or ("焦点问题：请输入" if language.startswith("zh") else "Focus question")
    banner = _focus_banner(focus, language)
    return {
        "type": "concept_map",
        "topic": banner,
        "focus_question": focus,
        "nodes": [
            {
                "id": FOCUS_NODE_ID,
                "type": "topic",
                "text": banner,
                "style": dict(FOCUS_BANNER_STYLE),
                "data": {"novakRole": "focus_question"},
            }
        ],
        "connections": [],
    }


def _legacy_concept_labels(spec: dict[str, Any]) -> list[str]:
    labels: list[str] = []
    seen: set[str] = set()

    def add(raw: Any) -> None:
        text = _clean(raw)
        key = text.casefold()
        if not text or key in seen:
            return
        seen.add(key)
        labels.append(text)

    units = spec.get("concept_units")
    if isinstance(units, list):
        for unit in units:
            if isinstance(unit, dict):
                add(unit.get("label") or unit.get("text"))
            else:
                add(unit)
    concepts = spec.get("concepts")
    if isinstance(concepts, list):
        for item in concepts:
            if isinstance(item, dict):
                add(item.get("text") or item.get("label"))
            else:
                add(item)
    return labels


def _legacy_relationships(spec: dict[str, Any]) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    raw = spec.get("relationships")
    if not isinstance(raw, list):
        return rows
    for item in raw:
        if not isinstance(item, dict):
            continue
        source = _clean(item.get("from"))
        target = _clean(item.get("to"))
        if not source or not target or source == target:
            continue
        label = _clean(item.get("label")) or _DEFAULT_LINK
        rows.append((source, target, label))
    return rows


def _graph_from_legacy(spec: dict[str, Any], language: str) -> NovakGraphIR | None:
    focus = _clean(spec.get("focus_question") or spec.get("topic"))
    labels = _legacy_concept_labels(spec)
    topic = _clean(spec.get("topic"))
    if topic and topic.casefold() not in {label.casefold() for label in labels}:
        labels = [topic, *labels]
    if not focus:
        focus = labels[0] if labels else ""
    if not focus or not labels:
        return None

    concepts: list[NovakConcept] = []
    id_by_label: dict[str, str] = {}
    root_label = topic if topic and topic.casefold() in {label.casefold() for label in labels} else labels[0]
    for index, label in enumerate(labels):
        concept_id = f"c{index}"
        is_root = label.casefold() == root_label.casefold()
        concepts.append(
            NovakConcept(
                id=concept_id,
                label=label,
                level=0 if is_root else 1,
                branch_group="root" if is_root else "branch",
            )
        )
        id_by_label[label.casefold()] = concept_id

    propositions: list[NovakProposition] = []
    for source, target, label in _legacy_relationships(spec):
        from_id = id_by_label.get(source.casefold())
        to_id = id_by_label.get(target.casefold())
        if not from_id or not to_id:
            continue
        propositions.append(NovakProposition(from_concept=from_id, linking_phrase=label, to_concept=to_id))

    root_id = id_by_label.get(root_label.casefold())
    return NovakGraphIR(
        focus_question=focus,
        language=language,
        root_concept_id=root_id,
        concepts=concepts,
        propositions=propositions,
    )


def _node_text(node: dict[str, Any]) -> str:
    return _clean(node.get("text") or node.get("label"))


def _is_linking_phrase(node: dict[str, Any]) -> bool:
    data = node.get("data")
    role = data.get("novakRole") if isinstance(data, dict) else None
    return str(node.get("type") or "") == "linking_phrase" or role == "linking_phrase"


def _persist_needs_legacy_compile(spec: dict[str, Any]) -> bool:
    nodes = spec.get("nodes")
    if not isinstance(nodes, list):
        return False
    if any(_is_linking_phrase(node) for node in nodes if isinstance(node, dict)):
        return False
    connections = spec.get("connections")
    if not isinstance(connections, list):
        return False
    return any(_clean(connection.get("label")) for connection in connections if isinstance(connection, dict))


def _legacy_from_labeled_persist(spec: dict[str, Any]) -> dict[str, Any]:
    nodes = [node for node in spec.get("nodes", []) if isinstance(node, dict)]
    by_id = {str(node.get("id")): node for node in nodes if node.get("id")}
    concepts: list[str] = []
    topic = _clean(spec.get("focus_question") or spec.get("topic"))
    for node in nodes:
        if _is_linking_phrase(node):
            continue
        text = _node_text(node)
        node_id = str(node.get("id") or "")
        is_focus = node_id in {"focus-question", "topic"} or str(node.get("type") or "") == "topic"
        if is_focus:
            if not topic:
                topic = text
            continue
        if text:
            concepts.append(text)
    relationships: list[dict[str, str]] = []
    connections = spec.get("connections")
    if isinstance(connections, list):
        for connection in connections:
            if not isinstance(connection, dict):
                continue
            source = by_id.get(str(connection.get("source") or ""))
            target = by_id.get(str(connection.get("target") or ""))
            if source is None or target is None:
                continue
            relationships.append(
                {
                    "from": _node_text(source),
                    "to": _node_text(target),
                    "label": _clean(connection.get("label")) or _DEFAULT_LINK,
                }
            )
    return {"topic": topic, "concepts": concepts, "relationships": relationships}


def ensure_novak_concept_map_spec(
    spec: dict[str, Any],
    *,
    language: str = "zh",
) -> dict[str, Any]:
    """Return a Novak persist spec, compiling a legacy template when needed."""
    working = spec
    if is_concept_map_persist_spec(spec):
        if not _persist_needs_legacy_compile(spec):
            out = dict(spec)
            out["type"] = "concept_map"
            return out
        working = _legacy_from_labeled_persist(spec)
    graph = _graph_from_legacy(working, language)
    if graph is None:
        focus = _clean(working.get("focus_question") or working.get("topic"))
        return blank_novak_concept_map_spec(focus, language=language)
    return compile_novak_ir_to_mindgraph_spec(graph).canvas_spec


def relationships_from_concept_map_spec(spec: dict[str, Any]) -> list[dict[str, str]]:
    """Read labeled propositions from persist linking phrases or a legacy list."""
    if not is_concept_map_persist_spec(spec):
        return [{"from": source, "to": target, "label": label} for source, target, label in _legacy_relationships(spec)]

    nodes = [node for node in spec.get("nodes", []) if isinstance(node, dict)]
    by_id = {str(node.get("id")): node for node in nodes if node.get("id")}
    neighbors: dict[str, list[str]] = {}
    connections = spec.get("connections")
    if isinstance(connections, list):
        for connection in connections:
            if not isinstance(connection, dict):
                continue
            source = str(connection.get("source") or "")
            target = str(connection.get("target") or "")
            if source and target:
                neighbors.setdefault(source, []).append(target)
                neighbors.setdefault(target, []).append(source)

    rows: list[dict[str, str]] = []
    for node in nodes:
        if not _is_linking_phrase(node):
            continue
        phrase_id = str(node.get("id") or "")
        concept_ids = [
            other for other in neighbors.get(phrase_id, []) if other in by_id and not _is_linking_phrase(by_id[other])
        ]
        if len(concept_ids) < 2:
            continue
        rows.append(
            {
                "from": _node_text(by_id[concept_ids[0]]),
                "to": _node_text(by_id[concept_ids[1]]),
                "label": _node_text(node),
            }
        )
    return rows
