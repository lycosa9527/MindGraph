"""Deterministic Novak compile path: registry, validation, and canvas persist spec."""

from __future__ import annotations

from agents import get_agent
from agents.novak_concept_map import NovakConceptMapAgent
from agents.novak_concept_map.mindgraph_adapter import compile_novak_ir_to_mindgraph_spec
from agents.novak_concept_map.schema import NovakConcept, NovakGraphIR, NovakProposition
from agents.novak_concept_map.validator import validate_novak_graph


def _season_graph() -> NovakGraphIR:
    """Build a small valid Novak IR used by compile tests."""
    concepts = [
        NovakConcept(id="c0", label="四季", level=0, branch_group="root"),
        NovakConcept(id="c1", label="太阳光照", level=1, branch_group="driver"),
        NovakConcept(id="c2", label="地轴倾斜", level=1, branch_group="driver"),
        NovakConcept(id="c3", label="温度变化", level=2, branch_group="effect"),
        NovakConcept(id="c4", label="昼夜长短", level=2, branch_group="effect"),
        NovakConcept(
            id="c5",
            label="植物生长",
            level=3,
            branch_group="effect",
            node_type="example",
        ),
        NovakConcept(id="c6", label="候鸟迁徙", level=3, branch_group="life"),
    ]
    propositions = [
        NovakProposition(from_concept="c0", linking_phrase="决定于", to_concept="c1"),
        NovakProposition(from_concept="c0", linking_phrase="源于", to_concept="c2"),
        NovakProposition(from_concept="c1", linking_phrase="导致", to_concept="c3"),
        NovakProposition(from_concept="c2", linking_phrase="造成", to_concept="c4"),
        NovakProposition(from_concept="c3", linking_phrase="影响", to_concept="c5"),
        NovakProposition(from_concept="c4", linking_phrase="促使", to_concept="c6"),
        NovakProposition(
            from_concept="c1",
            linking_phrase="改变",
            to_concept="c4",
            is_cross_link=True,
        ),
    ]
    return NovakGraphIR(
        focus_question="为什么地球上会有四季变化？",
        language="zh",
        root_concept_id="c0",
        concepts=concepts,
        propositions=propositions,
    )


def test_concept_map_agent_is_novak() -> None:
    """Diagram type concept_map resolves to the Novak generator."""
    agent = get_agent("concept_map")
    assert isinstance(agent, NovakConceptMapAgent)


def test_validate_novak_graph_accepts_hierarchy_with_cross_link() -> None:
    """A connected hierarchy with one cross-link passes deterministic checks."""
    report = validate_novak_graph(_season_graph())
    assert report.is_valid, report.format_feedback_for_llm()
    assert report.metrics.cross_link_count >= 1
    assert report.metrics.topology_class == "Net"


def test_compile_novak_ir_emits_bipartite_canvas_spec() -> None:
    """Compiled persist specs carry a focus banner, linking phrases, and edges."""
    compiled = compile_novak_ir_to_mindgraph_spec(_season_graph())
    spec = compiled.canvas_spec
    node_types = {node["type"] for node in spec["nodes"]}
    assert spec["type"] == "concept_map"
    assert spec["focus_question"] == "为什么地球上会有四季变化？"
    assert "topic" in node_types
    assert "linking_phrase" in node_types
    assert "branch" in node_types
    assert spec["connections"]
    phrase_ids = {node["id"] for node in spec["nodes"] if node["type"] == "linking_phrase"}
    linked = {
        endpoint
        for conn in spec["connections"]
        for endpoint in (conn["source"], conn["target"])
        if endpoint in phrase_ids
    }
    assert linked == phrase_ids
