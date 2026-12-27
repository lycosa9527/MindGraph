"""
Adapter translating compiled Novak concept maps into MindGraph Canvas Persist Specs.

Emits MindGraph's native `{type, focus_question, nodes, connections}` format using
the unified visual style locked in M1:
- All concept and example nodes use CmapTools-style rounded-rectangle boxes aligned to MindGraph's default theme palette
- Shared linking phrases use independent borderless `linking_phrase` nodes
- All edges are unified solid straight #4A72D4 lines with locked handles & arrowheads
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agents.novak_concept_map.bipartite_folder import export_to_cxl, fold_to_bipartite
from agents.novak_concept_map.layout_engine import (
    FOCUS_NODE_ID,
    LayoutConfig,
    compute_novak_layout,
)
from agents.novak_concept_map.schema import (
    BipartiteConceptMap,
    NovakGraphIR,
    NovakLayoutResult,
    NovakValidationReport,
)
from agents.novak_concept_map.validator import ValidatorConfig, validate_novak_graph

NOVAK_DEFAULT_THEME_ID = "rainbow"
NOVAK_STROKE_COLOR = "#4A72D4"
NOVAK_EDGE_WIDTH = 1.8

CONCEPT_NODE_STYLE: dict[str, Any] = {
    "backgroundColor": "#e9eefa",
    "borderColor": NOVAK_STROKE_COLOR,
    "borderWidth": 2,
    "borderStyle": "solid",
    "borderRadius": 10,
    "nodeShape": "rounded",
    "textColor": "#2a3d66",
    "fontSize": 15,
    "fontWeight": "bold",
}

ROOT_NODE_STYLE: dict[str, Any] = {
    **CONCEPT_NODE_STYLE,
    "borderWidth": 2.4,
    "fontSize": 17,
}

FOCUS_BANNER_STYLE: dict[str, Any] = {
    "backgroundColor": "#3B5BDB",
    "borderColor": "#3B5BDB",
    "borderWidth": 1.5,
    "borderStyle": "solid",
    "borderRadius": 6,
    "nodeShape": "rounded",
    "textColor": "#ffffff",
    "fontSize": 15,
    "fontWeight": "bold",
}

UNIFIED_EDGE_STYLE: dict[str, Any] = {
    "strokeColor": NOVAK_STROKE_COLOR,
    "strokeWidth": NOVAK_EDGE_WIDTH,
}


@dataclass(frozen=True)
class CompiledNovakResult:
    """Bundled output of deterministic validation, folding, layout, and adapters."""

    validation: NovakValidationReport
    bipartite: BipartiteConceptMap
    layout: NovakLayoutResult
    canvas_spec: dict[str, Any]
    cxl_xml: str


def _focus_banner_label(focus_question: str, language: str) -> str:
    """Format focus question banner with localized prefix."""
    stripped = focus_question.strip()
    is_zh = language.lower().startswith("zh")
    prefix = "焦点问题：" if is_zh else "Focus question: "
    if stripped.startswith(prefix):
        return stripped
    return f"{prefix}{stripped}"


def to_mindgraph_canvas_spec(
    bipartite: BipartiteConceptMap,
    layout: NovakLayoutResult,
    validation: NovakValidationReport | None = None,
) -> dict[str, Any]:
    """Build a MindGraph Canvas Persist Spec from a laid-out bipartite concept map."""
    nodes: list[dict[str, Any]] = []
    connections: list[dict[str, Any]] = []

    banner_label = _focus_banner_label(bipartite.focus_question, bipartite.language)
    focus_box = layout.nodes.get(FOCUS_NODE_ID)
    if focus_box is not None:
        nodes.append(
            {
                "id": FOCUS_NODE_ID,
                "type": "topic",
                "text": banner_label,
                "position": {"x": focus_box.x, "y": focus_box.y},
                "style": dict(FOCUS_BANNER_STYLE),
                "data": {
                    "novakRole": "focus_question",
                    "estimatedWidth": focus_box.width,
                    "estimatedHeight": focus_box.height,
                },
            }
        )

    root_id = bipartite.root_concept_id
    for concept in bipartite.concepts:
        box = layout.nodes.get(concept.id)
        if box is None:
            continue
        is_root = concept.id == root_id
        role = "root" if is_root else ("example" if concept.node_type == "example" else "concept")
        style = dict(ROOT_NODE_STYLE if is_root else CONCEPT_NODE_STYLE)
        node_data: dict[str, Any] = {
            "novakRole": role,
            "level": concept.level,
            "branchGroup": concept.branch_group,
            "estimatedWidth": box.width,
            "estimatedHeight": box.height,
        }
        if concept.source_evidence:
            node_data["sourceEvidence"] = concept.source_evidence
        nodes.append(
            {
                "id": concept.id,
                "type": "branch",
                "text": concept.label,
                "position": {"x": box.x, "y": box.y},
                "style": style,
                "data": node_data,
            }
        )

    for phrase in bipartite.linking_phrases:
        box = layout.nodes.get(phrase.id)
        if box is None:
            continue
        nodes.append(
            {
                "id": phrase.id,
                "type": "linking_phrase",
                "text": phrase.label,
                "position": {"x": box.x, "y": box.y},
                "data": {
                    "novakRole": "linking_phrase",
                    "propositionType": phrase.proposition_type,
                    "isCrossLink": phrase.is_cross_link,
                    "estimatedWidth": box.width,
                    "estimatedHeight": box.height,
                },
            }
        )

    for edge in bipartite.edges:
        route = layout.edges.get(edge.id)
        conn: dict[str, Any] = {
            "id": edge.id,
            "source": edge.source,
            "target": edge.target,
            "arrowheadDirection": "target" if edge.has_arrow else "none",
            "arrowheadLocked": True,
            "handlesLocked": False,
            "style": dict(UNIFIED_EDGE_STYLE),
        }
        if route is not None:
            conn["sourcePosition"] = route.source_side
            conn["targetPosition"] = route.target_side
            conn["sourceHandle"] = route.source_handle
            conn["targetHandle"] = route.target_handle
        connections.append(conn)

    novak_meta: dict[str, Any] = {
        "schemaVersion": "1.0",
        "domain": bipartite.domain,
        "branchOrder": list(layout.branch_order),
        "crossingCount": layout.crossing_count,
        "canvasSize": {"width": layout.canvas_width, "height": layout.canvas_height},
        "parkingLot": list(bipartite.parking_lot),
    }
    if validation is not None:
        novak_meta["isValid"] = validation.is_valid
        novak_meta["metrics"] = validation.metrics.model_dump()
        novak_meta["score"] = validation.score.model_dump()

    return {
        "type": "concept_map",
        "_mindmap_theme": NOVAK_DEFAULT_THEME_ID,
        "topic": banner_label,
        "focus_question": bipartite.focus_question,
        "nodes": nodes,
        "connections": connections,
        "novak_meta": novak_meta,
    }


def compile_novak_ir_to_mindgraph_spec(
    graph_ir: NovakGraphIR,
    *,
    validator_config: ValidatorConfig | None = None,
    layout_config: LayoutConfig | None = None,
) -> CompiledNovakResult:
    """Run the full deterministic pipeline: validate -> fold -> layout -> Canvas Spec + CXL."""
    validation = validate_novak_graph(graph_ir, config=validator_config)
    bipartite = fold_to_bipartite(graph_ir)
    layout = compute_novak_layout(bipartite, config=layout_config)
    canvas_spec = to_mindgraph_canvas_spec(bipartite, layout, validation=validation)
    cxl_xml = export_to_cxl(bipartite, layout=layout)
    return CompiledNovakResult(
        validation=validation,
        bipartite=bipartite,
        layout=layout,
        canvas_spec=canvas_spec,
        cxl_xml=cxl_xml,
    )
