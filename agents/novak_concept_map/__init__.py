"""
Novak hierarchical concept map engine and multi-stage LLM agent (isolated from legacy code).

Provides:
- M2 deterministic core: Pydantic schemas, NetworkX/Vossen structural validator,
  IHMC CXL-isomorphic bipartite folder, pure-Python Sugiyama layered layout engine,
  and MindGraph Canvas Persist Spec compiler.
- M3 multi-stage LLM generator: bilingual 5-stage prompt pipeline, bounded
  validator-driven critic-refinement loop, and NovakConceptMapAgent(BaseAgent).
"""

from agents.novak_concept_map.agent import NovakConceptMapAgent
from agents.novak_concept_map.bipartite_folder import export_to_cxl, fold_to_bipartite
from agents.novak_concept_map.chat_editor import (
    ChatEditSummary,
    NovakChatEditResult,
    apply_novak_chat_operations,
    run_novak_chat_edit,
)
from agents.novak_concept_map.layout_engine import (
    FOCUS_NODE_ID,
    LayoutConfig,
    compute_novak_layout,
    estimate_text_box,
)
from agents.novak_concept_map.mindgraph_adapter import (
    CompiledNovakResult,
    compile_novak_ir_to_mindgraph_spec,
    to_mindgraph_canvas_spec,
)
from agents.novak_concept_map.pipeline import (
    LLMStageCaller,
    LLMStageRequest,
    NovakPipelineConfig,
    NovakPipelineResult,
    apply_semantic_audit_patches,
    detect_prompt_language,
    run_novak_generation_pipeline,
    sanitize_graph_ir,
)
from agents.novak_concept_map.schema import (
    BipartiteConceptMap,
    BipartiteEdge,
    BipartiteLinkingPhrase,
    EdgeRouteLayout,
    FocusBrief,
    NodeBoxLayout,
    NovakConcept,
    NovakGraphIR,
    NovakLayoutResult,
    NovakProposition,
    NovakScoreSummary,
    NovakValidationReport,
    SemanticAuditPatch,
    TargetGradeKind,
    ValidationIssue,
    VossenTopologyMetrics,
)
from agents.novak_concept_map.validator import (
    BANNED_LINKING_PHRASES,
    ValidatorConfig,
    validate_novak_graph,
)

__all__ = [
    "BANNED_LINKING_PHRASES",
    "BipartiteConceptMap",
    "BipartiteEdge",
    "BipartiteLinkingPhrase",
    "ChatEditSummary",
    "CompiledNovakResult",
    "EdgeRouteLayout",
    "FOCUS_NODE_ID",
    "FocusBrief",
    "LLMStageCaller",
    "LLMStageRequest",
    "LayoutConfig",
    "NodeBoxLayout",
    "NovakChatEditResult",
    "NovakConcept",
    "NovakConceptMapAgent",
    "NovakGraphIR",
    "NovakLayoutResult",
    "NovakPipelineConfig",
    "NovakPipelineResult",
    "NovakProposition",
    "NovakScoreSummary",
    "NovakValidationReport",
    "SemanticAuditPatch",
    "TargetGradeKind",
    "ValidationIssue",
    "ValidatorConfig",
    "VossenTopologyMetrics",
    "apply_novak_chat_operations",
    "apply_semantic_audit_patches",
    "compile_novak_ir_to_mindgraph_spec",
    "compute_novak_layout",
    "detect_prompt_language",
    "estimate_text_box",
    "export_to_cxl",
    "fold_to_bipartite",
    "run_novak_chat_edit",
    "run_novak_generation_pipeline",
    "sanitize_graph_ir",
    "to_mindgraph_canvas_spec",
    "validate_novak_graph",
]
