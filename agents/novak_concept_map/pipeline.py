"""
Multi-stage LLM pipeline and critic-refinement loop for Novak concept maps.

Orchestrates the 5 pedagogical LLM stages + deterministic sanitization +
NetworkX/Vossen validation + M2 bipartite folding & Sugiyama layout compilation.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from agents.core.generate_events import EventEmitter, GenerateGraphEvent
from agents.core.json_parser import extract_json_from_response
from agents.novak_concept_map.layout_engine import LayoutConfig
from agents.novak_concept_map.mindgraph_adapter import (
    CompiledNovakResult,
    compile_novak_ir_to_mindgraph_spec,
)
from agents.novak_concept_map.prompts import (
    BranchGroupSpec,
    build_backbone_prompt,
    build_critic_refine_prompt,
    build_cross_links_prompt,
    build_focus_analyzer_prompt,
    build_parking_lot_prompt,
    build_semantic_fact_audit_prompt,
    is_zh_language,
)
from agents.novak_concept_map.schema import (
    ConceptNodeKind,
    FocusBrief,
    LayoutHintKind,
    NovakConcept,
    NovakGraphIR,
    NovakProposition,
    NovakValidationReport,
    PropositionKind,
    SemanticAuditPatch,
    TargetGradeKind,
)
from agents.novak_concept_map.validator import (
    BANNED_LINKING_PHRASES,
    ValidatorConfig,
    validate_novak_graph,
)
from services.infrastructure.http.error_handler import (
    LLMAccessDeniedError,
    LLMContentFilterError,
    LLMInvalidParameterError,
    LLMModelNotFoundError,
    LLMQuotaExhaustedError,
    ThinkingCoinInsufficientError,
    UserDailyTokenCapExceededError,
)

logger = logging.getLogger(__name__)

_CJK_DETECT_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
_TRAILING_SENTENCE_PUNCT_RE = re.compile(r"[。！？?!；;]+$")
_NON_SLUG_RE = re.compile(r"[^a-z0-9_]+")
_ROUTER_INSTRUCTIONS_MARKERS: tuple[str, ...] = (
    "\n\n【用户要求】\n",
    "\n\nUser requirements:\n",
)
_FOCUS_PREFIX_RE = re.compile(r"^(?:焦点问题\s*[：:]\s*|focus\s+question\s*:\s*)", re.IGNORECASE)
_ZH_ELLIPSIS_RE = re.compile(r"(?:\.{2,}|…+)")
_ZH_DISCONTINUOUS_PREP_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"^(为)("
        r"提供|奠定|奠基|创造|开辟|铺平|打下|准备|储备|积蓄|输送|供给|供应|赋予|注入|带来|"
        r"确立|建立|形成|产生|发展|成长|演化|演变|转化|过渡|实现|推进|推动|促进|构建|搭建|"
        r"争取|赢得|保障|支撑|支持|服务|作准备|做准备|作铺垫|做铺垫|埋下|留下|指明|开启|打开|"
        r"扫清|扫除|清除|消除|解除|破除|打破|积累|筹集|补充|补给|奉献|贡献|树立|打造|培育"
        r")"
    ),
    re.compile(
        r"^(由)("
        r"主导|决定|控制|驱动|引发|引起|构成|组成|产生|激化|促成|推动|调节|调控|制约|支配|"
        r"催化|合成|分泌|运输|吸收|转化|影响|造成|导致|发动|领导|制定|颁布|提出|创立|发现|发明"
        r")"
    ),
    re.compile(r"^(对)(产生|起到|起|具有|造成|施加|进行|发挥|形成|构成)"),
    re.compile(r"^(给)(带来|提供|造成|赋予|注入|留下)"),
    re.compile(r"^(向)(提供|输送|传递|输出|供应|转化|过渡|演变|演化|发展|扩展|扩散|辐射|转移)"),
    re.compile(r"^([把将])(转化为|转化成|变成|变为|分解为|划分为|分为|归为|视作|视为|引入|输入|输出|输送)"),
)


def normalize_linking_phrase(raw_phrase: str) -> str:
    """Normalize whitespace, Chinese ellipsis style, and missing object slots in linking phrases.

    Repairs objectless Chinese discontinuous prepositional frames emitted by LLMs, e.g.:
    - '为确立提供思想基础' -> '为……确立提供思想基础'
    - '为提供社会基础' -> '为……提供社会基础'
    - '由主导' -> '由……主导'
    - '为...提供条件' -> '为……提供条件'
    """
    cleaned = " ".join((raw_phrase or "").strip().split())
    if not cleaned:
        return ""
    if not _CJK_DETECT_RE.search(cleaned):
        return cleaned

    cleaned = _ZH_ELLIPSIS_RE.sub("……", cleaned)
    if "……" in cleaned:
        return cleaned

    for pattern in _ZH_DISCONTINUOUS_PREP_PATTERNS:
        match = pattern.match(cleaned)
        if match:
            prep = match.group(1)
            rest = cleaned[len(prep) :]
            return f"{prep}……{rest}"

    return cleaned

PASSTHROUGH_LLM_ERRORS = (
    UserDailyTokenCapExceededError,
    ThinkingCoinInsufficientError,
    LLMContentFilterError,
    LLMQuotaExhaustedError,
    LLMAccessDeniedError,
    LLMModelNotFoundError,
    LLMInvalidParameterError,
)

ACTIONABLE_WARNING_CODES: frozenset[str] = frozenset(
    {
        "TOO_FEW_CROSS_LINKS",
        "TOO_MANY_CROSS_LINKS",
        "LOW_DYNAMIC_PROPOSITION_RATIO",
        "SHALLOW_HIERARCHY",
        "OVERWIDE_ROW",
        "EMPTY_TOP_BRANCH",
        "BRANCH_IMBALANCE",
        "CONCEPT_COUNT_BELOW_TARGET",
        "LINKING_PHRASE_TOO_LONG",
        "HORIZONTAL_CHAIN_LEVEL_MISMATCH",
        "MISSING_EXAMPLES",
        "MISSING_FOCUS_KEY_CONCEPT",
        "EXCESSIVE_ABSTRACT_JARGON",
    }
)


@dataclass(frozen=True)
class LLMStageRequest:
    """Parameters passed to the injected LLM caller for one pipeline stage."""

    stage_name: str
    prompt: str
    max_tokens: int
    temperature: float


LLMStageCaller = Callable[[LLMStageRequest], Awaitable[str | dict[Any, Any]]]


@dataclass(frozen=True)
class NovakPipelineConfig:
    """Tuning parameters for the 5-stage Novak LLM generation pipeline."""

    max_critic_rounds: int = 2
    always_run_semantic_audit: bool = False
    enable_fact_audit: bool = True
    max_json_retries_per_stage: int = 1
    focus_max_tokens: int = 1000
    parking_lot_max_tokens: int = 2400
    backbone_max_tokens: int = 3000
    cross_links_max_tokens: int = 1500
    fact_audit_max_tokens: int = 1000
    critic_max_tokens: int = 3800
    validator_config: ValidatorConfig = field(default_factory=ValidatorConfig)
    layout_config: LayoutConfig = field(default_factory=LayoutConfig)


@dataclass(frozen=True)
class NovakPipelineResult:
    """Full structured output of one Novak generation pipeline run."""

    focus_brief: FocusBrief
    graph_ir: NovakGraphIR
    compiled: CompiledNovakResult
    critic_rounds_used: int
    stages_completed: list[str]
    repair_summaries: list[str]


def preserve_user_focus_question(user_prompt: str) -> str:
    """Return the user's verbatim input for concept-map generation.

    Strips only router-appended generation_instructions suffixes (if present from
    auto-detected landing requests) and an accidental duplicate '焦点问题：' /
    'Focus question:' prefix so the user's exact wording and punctuation are
    never rewritten by the router or Stage-1 LLM.
    """
    text = (user_prompt or "").strip()
    if not text:
        return ""
    for marker in _ROUTER_INSTRUCTIONS_MARKERS:
        if marker in text:
            text = text.split(marker, 1)[0].strip()
    stripped = _FOCUS_PREFIX_RE.sub("", text, count=1).strip()
    return stripped or text


def detect_prompt_language(user_prompt: str, fallback: str = "zh") -> str:
    """Detect zh vs en directly from the prompt text when mixed/unspecified."""
    cleaned = user_prompt.strip()
    if not cleaned:
        return fallback
    if _CJK_DETECT_RE.search(cleaned):
        return "zh"
    if any("a" <= char.lower() <= "z" for char in cleaned):
        return "en"
    return fallback


def _check_cancelled(cancel_event: asyncio.Event | None) -> None:
    """Abort promptly when the caller cancels an in-flight generation."""
    if cancel_event is not None and cancel_event.is_set():
        raise asyncio.CancelledError("Novak concept map generation cancelled")


async def _emit_stage_progress(
    event_emit: EventEmitter | None,
    *,
    stage_key: str,
    stage_index: int,
    stage_total: int,
    topic: str,
    language: str,
    model: str | None = None,
) -> None:
    """Emit structured SSE progress events for MindGraph frontend consumers."""
    if event_emit is None:
        return
    zh_messages = {
        "focus_analyzer": "正在解析焦点问题、学段与核心维度...",
        "parking_lot": "正在提炼核心概念池并划分层级...",
        "backbone": "正在构建自上而下的层级主干命题...",
        "cross_links": "正在挖掘跨分支深层交叉连接...",
        "semantic_fact_audit": "正在进行学科事实与因果方向微审...",
        "critic_refine": "正在进行诺瓦克拓扑质检与定向优化...",
        "compile_layout": "正在折叠共享连接短语并计算零重叠排版...",
    }
    en_messages = {
        "focus_analyzer": "Analyzing focus question, grade level, and knowledge branches...",
        "parking_lot": "Building and ranking the concept parking lot...",
        "backbone": "Constructing top-down hierarchical backbone propositions...",
        "cross_links": "Synthesizing cross-branch integrative cross-links...",
        "semantic_fact_audit": "Running lightweight factual and causal-direction audit...",
        "critic_refine": "Running Novak topology audit and targeted refinement...",
        "compile_layout": "Folding shared linking phrases and computing layout...",
    }
    message = (zh_messages if is_zh_language(language) else en_messages).get(stage_key, stage_key)
    await event_emit(
        GenerateGraphEvent(
            event="progress",
            topic=topic,
            diagram_type="concept_map",
            model=model,
            message=message,
            extra={
                "stage": stage_key,
                "stage_index": stage_index,
                "stage_total": stage_total,
            },
        )
    )


async def _invoke_json_stage(
    llm_caller: LLMStageCaller,
    request: LLMStageRequest,
    *,
    max_retries: int,
    cancel_event: asyncio.Event | None,
) -> dict[str, Any]:
    """Call an LLM stage and parse its JSON response with bounded retry."""
    prompt = request.prompt
    last_preview = ""
    for attempt in range(max_retries + 1):
        _check_cancelled(cancel_event)
        raw_response = await llm_caller(
            LLMStageRequest(
                stage_name=request.stage_name,
                prompt=prompt,
                max_tokens=request.max_tokens,
                temperature=request.temperature if attempt == 0 else min(0.2, request.temperature),
            )
        )
        if isinstance(raw_response, dict):
            if "_error" not in raw_response:
                return raw_response
            last_preview = str(raw_response)[:240]
        else:
            parsed = extract_json_from_response(raw_response, allow_partial=False)
            if isinstance(parsed, dict) and "_error" not in parsed:
                return parsed
            last_preview = str(raw_response)[:240]

        if attempt < max_retries:
            logger.warning(
                "Novak stage '%s' returned non-JSON on attempt %d; retrying with strict JSON reminder.",
                request.stage_name,
                attempt + 1,
            )
            prompt = (
                f"{request.prompt}\n\n"
                "IMPORTANT: Your previous response could not be parsed as valid JSON. "
                "Return ONLY a single raw JSON object with double-quoted keys and strings, "
                "no markdown fences and no explanatory text."
            )

    raise ValueError(
        f"Novak stage '{request.stage_name}' failed to return valid JSON "
        f"after {max_retries + 1} attempt(s). Preview: {last_preview}"
    )


def _slugify_branch(raw_value: str, fallback_idx: int) -> str:
    """Normalize a branch group identifier into a clean non-root slug."""
    lowered = _NON_SLUG_RE.sub("_", raw_value.strip().lower()).strip("_")
    if not lowered or lowered == "root":
        return f"branch_{fallback_idx}"
    return lowered[:32]


def _clean_concept_label(raw_label: str) -> str:
    """Trim whitespace and accidental trailing sentence punctuation."""
    cleaned = " ".join(raw_label.strip().split())
    cleaned = _TRAILING_SENTENCE_PUNCT_RE.sub("", cleaned).strip()
    if cleaned.endswith(".") and not re.search(r"\d\.$", cleaned):
        cleaned = cleaned[:-1].strip()
    return cleaned


def _coerce_target_grade(raw_value: Any) -> TargetGradeKind:
    """Coerce Stage 1 target_grade string (English or Chinese) into TargetGradeKind."""
    text = str(raw_value or "").strip().lower()
    if text in ("primary", "elementary", "小学") or "小学" in text or "elementary" in text:
        return "primary"
    if text in ("middle", "junior", "初中") or "初中" in text or "middle" in text:
        return "middle"
    if text in ("high", "senior", "高中") or "高中" in text or "high" in text:
        return "high"
    if text in ("university", "college", "大学", "专业") or "大学" in text or "university" in text:
        return "university"
    return "general"


def _parse_must_include_concepts(raw_terms: Any, *, max_items: int = 8) -> list[str]:
    """Sanitize and deduplicate Stage 1 must-include core concepts."""
    if not isinstance(raw_terms, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in raw_terms:
        cleaned = _clean_concept_label(str(item or ""))
        if not cleaned or len(cleaned) > 20:
            continue
        norm = " ".join(cleaned.lower().split())
        if norm in seen:
            continue
        seen.add(norm)
        result.append(cleaned)
        if len(result) >= max_items:
            break
    return result


def _parse_focus_stage(
    data: dict[str, Any],
    *,
    user_prompt: str,
    language: str,
) -> tuple[FocusBrief, list[BranchGroupSpec]]:
    """Coerce Stage 1 JSON into a typed FocusBrief and ordered branch specs."""
    preserved_input = preserve_user_focus_question(user_prompt)
    focus_question = preserved_input or user_prompt.strip()
    root_concept = _clean_concept_label(str(data.get("root_concept") or ""))
    if not root_concept:
        fallback_root = "核心概念" if is_zh_language(language) else "Core Concept"
        root_concept = _clean_concept_label(focus_question)[:16] or fallback_root
    domain = str(data.get("domain") or "").strip()
    target_grade = _coerce_target_grade(data.get("target_grade"))
    must_include_concepts = _parse_must_include_concepts(data.get("must_include_concepts"))
    subject_artifacts_hint = " ".join(str(data.get("subject_artifacts_hint") or "").strip().split())[:240]
    resolved_lang = str(data.get("language") or language).strip().lower()
    if resolved_lang not in ("zh", "en"):
        resolved_lang = language

    raw_branches = data.get("branch_groups")
    branch_specs: list[BranchGroupSpec] = []
    seen_ids: set[str] = set()
    if isinstance(raw_branches, list):
        for idx, item in enumerate(raw_branches, start=1):
            if isinstance(item, dict):
                raw_id = str(item.get("id") or item.get("name") or f"branch_{idx}")
                title = str(item.get("title") or item.get("name") or raw_id).strip()
                scope = str(item.get("scope") or item.get("description") or title).strip()
            else:
                raw_id = str(item)
                title = raw_id.strip()
                scope = title
            group_id = _slugify_branch(raw_id, idx)
            if group_id in seen_ids:
                group_id = f"{group_id}_{idx}"
            seen_ids.add(group_id)
            branch_specs.append(BranchGroupSpec(group_id=group_id, title=title, scope=scope))

    if not branch_specs:
        is_zh = is_zh_language(resolved_lang)
        branch_specs = [
            BranchGroupSpec("structure", "结构与组成" if is_zh else "Structure", "Core components"),
            BranchGroupSpec("mechanism", "核心机制" if is_zh else "Mechanism", "Key causal processes"),
            BranchGroupSpec("impact", "结果与应用" if is_zh else "Impact", "Outcomes and examples"),
        ]

    brief = FocusBrief(
        original_query=focus_question,
        focus_question=focus_question,
        root_concept=root_concept,
        branch_groups=[spec.group_id for spec in branch_specs],
        language=resolved_lang,
        domain=domain,
        target_grade=target_grade,
        must_include_concepts=must_include_concepts,
        subject_artifacts_hint=subject_artifacts_hint,
    )
    return brief, branch_specs


def _coerce_node_type(raw_value: Any) -> ConceptNodeKind:
    """Coerce raw LLM node_type string into literal ConceptNodeKind."""
    return "example" if str(raw_value or "").strip().lower() == "example" else "concept"


def _coerce_prop_type(raw_value: Any) -> PropositionKind:
    """Coerce raw LLM proposition_type string into literal PropositionKind."""
    return "static" if str(raw_value or "").strip().lower() == "static" else "dynamic"


def _coerce_layout_hint(raw_value: Any) -> LayoutHintKind:
    """Coerce raw LLM layout_hint string into literal LayoutHintKind."""
    return "horizontal_chain" if str(raw_value or "").strip().lower() == "horizontal_chain" else "vertical"


def _parse_concepts_payload(
    raw_concepts: Any,
    *,
    root_concept_fallback: str,
    default_branch: str,
) -> tuple[list[NovakConcept], dict[str, str]]:
    """
    Parse and deduplicate concepts, returning (concepts, alias_to_canonical_id).

    Builds a lookup mapping original ids, normalized labels, and variants to the
    surviving canonical concept id so downstream propositions resolve reliably.
    """
    concepts: list[NovakConcept] = []
    alias_to_id: dict[str, str] = {}
    label_to_id: dict[str, str] = {}
    used_ids: set[str] = set()

    if isinstance(raw_concepts, list):
        for idx, item in enumerate(raw_concepts, start=1):
            if not isinstance(item, dict):
                continue
            raw_label = _clean_concept_label(str(item.get("label") or item.get("text") or ""))
            if not raw_label:
                continue
            raw_id = str(item.get("id") or f"c{idx}").strip() or f"c{idx}"
            norm_label = " ".join(raw_label.lower().split())

            if norm_label in label_to_id:
                canonical_id = label_to_id[norm_label]
                alias_to_id[raw_id] = canonical_id
                continue

            cid = raw_id
            if cid in used_ids:
                cid = f"c{len(concepts) + 1}"
                while cid in used_ids:
                    cid = f"{cid}_x"

            try:
                level_val = int(item.get("level", 0 if not concepts else 1))
            except (TypeError, ValueError):
                level_val = 0 if not concepts else 1
            level_val = max(0, min(8, level_val))

            branch_raw = str(item.get("branch_group") or default_branch).strip() or default_branch
            raw_variants = item.get("variants")
            variants = (
                [str(v).strip() for v in raw_variants if str(v).strip()]
                if isinstance(raw_variants, list)
                else []
            )

            concept = NovakConcept(
                id=cid,
                label=raw_label,
                level=level_val,
                branch_group=branch_raw,
                node_type=_coerce_node_type(item.get("node_type")),
                variants=variants,
                source_evidence=(
                    str(item["source_evidence"]).strip()
                    if item.get("source_evidence")
                    else None
                ),
            )
            concepts.append(concept)
            used_ids.add(cid)
            label_to_id[norm_label] = cid
            alias_to_id[raw_id] = cid
            alias_to_id[cid] = cid
            alias_to_id[norm_label] = cid
            for variant in variants:
                alias_to_id[" ".join(variant.lower().split())] = cid

    if not concepts:
        root = NovakConcept(id="c1", label=root_concept_fallback, level=0, branch_group="root")
        concepts.append(root)
        alias_to_id["c1"] = "c1"
        alias_to_id[" ".join(root_concept_fallback.lower().split())] = "c1"
        return concepts, alias_to_id

    # Guarantee exactly one Level-0 root concept.
    level_zero_indices = [idx for idx, concept in enumerate(concepts) if concept.level == 0]
    if not level_zero_indices:
        min_idx = min(range(len(concepts)), key=lambda idx: concepts[idx].level)
        root_idx = min_idx
    else:
        root_idx = level_zero_indices[0]

    normalized_concepts: list[NovakConcept] = []
    for idx, concept in enumerate(concepts):
        if idx == root_idx:
            normalized_concepts.append(
                concept.model_copy(update={"level": 0, "branch_group": "root", "node_type": "concept"})
            )
        else:
            new_level = concept.level if concept.level >= 1 else 1
            new_branch = default_branch if concept.branch_group == "root" else concept.branch_group
            normalized_concepts.append(
                concept.model_copy(update={"level": new_level, "branch_group": new_branch})
            )

    return normalized_concepts, alias_to_id


def _resolve_endpoint(raw_endpoint: Any, alias_to_id: dict[str, str]) -> str:
    """Resolve raw concept id or label to canonical concept id."""
    text = str(raw_endpoint or "").strip()
    if not text:
        return ""
    if text in alias_to_id:
        return alias_to_id[text]
    norm = " ".join(text.lower().split())
    return alias_to_id.get(norm, text)


def _parse_propositions_payload(
    raw_props: Any,
    alias_to_id: dict[str, str],
    *,
    force_cross_link: bool = False,
) -> list[NovakProposition]:
    """Parse raw proposition dicts, resolving aliases and deduplicating."""
    parsed: list[NovakProposition] = []
    seen_triples: set[tuple[str, str, str]] = set()
    if not isinstance(raw_props, list):
        return parsed

    for item in raw_props:
        if not isinstance(item, dict):
            continue
        src = _resolve_endpoint(item.get("from_concept") or item.get("source"), alias_to_id)
        tgt = _resolve_endpoint(item.get("to_concept") or item.get("target"), alias_to_id)
        phrase = normalize_linking_phrase(str(item.get("linking_phrase") or item.get("label") or ""))
        if not src or not tgt or not phrase or src == tgt:
            continue
        triple_key = (src, " ".join(phrase.lower().split()), tgt)
        if triple_key in seen_triples:
            continue
        seen_triples.add(triple_key)
        is_cross = True if force_cross_link else bool(item.get("is_cross_link", False))
        parsed.append(
            NovakProposition(
                from_concept=src,
                linking_phrase=phrase,
                to_concept=tgt,
                proposition_type=_coerce_prop_type(item.get("proposition_type")),
                is_cross_link=is_cross,
                layout_hint=_coerce_layout_hint(item.get("layout_hint")),
                rationale=str(item["rationale"]).strip() if item.get("rationale") else None,
            )
        )
    return parsed


def sanitize_graph_ir(
    brief: FocusBrief,
    raw_concepts: Any,
    raw_propositions: Any,
    *,
    raw_branch_order: Any = None,
    raw_parking_lot: Any = None,
) -> NovakGraphIR:
    """Assemble and deterministically sanitize a NovakGraphIR from raw LLM dicts."""
    default_branch = brief.branch_groups[0] if brief.branch_groups else "main"
    concepts, alias_to_id = _parse_concepts_payload(
        raw_concepts,
        root_concept_fallback=brief.root_concept,
        default_branch=default_branch,
    )
    propositions = _parse_propositions_payload(raw_propositions, alias_to_id)

    branch_order: list[str] = []
    if isinstance(raw_branch_order, list):
        for group in raw_branch_order:
            text = str(group).strip()
            if text and text != "root" and text not in branch_order:
                branch_order.append(text)
    for group in brief.branch_groups:
        if group and group != "root" and group not in branch_order:
            branch_order.append(group)

    parking_lot: list[str] = []
    concept_labels_lower = {" ".join(c.label.lower().split()) for c in concepts}
    if isinstance(raw_parking_lot, list):
        for item in raw_parking_lot:
            text = _clean_concept_label(str(item))
            if text and " ".join(text.lower().split()) not in concept_labels_lower and text not in parking_lot:
                parking_lot.append(text)

    root_id = next((c.id for c in concepts if c.level == 0), concepts[0].id)
    return NovakGraphIR(
        focus_question=brief.focus_question,
        language=brief.language,
        domain=brief.domain,
        target_grade=brief.target_grade,
        must_include_concepts=list(brief.must_include_concepts),
        subject_artifacts_hint=brief.subject_artifacts_hint,
        root_concept_id=root_id,
        branch_order=branch_order,
        concepts=concepts,
        propositions=propositions,
        parking_lot=parking_lot,
    )


def _merge_cross_links(
    base_ir: NovakGraphIR,
    raw_cross_links: Any,
) -> NovakGraphIR:
    """Merge valid non-duplicate Stage 4 cross-links into the backbone NovakGraphIR."""
    alias_to_id: dict[str, str] = {}
    for concept in base_ir.concepts:
        alias_to_id[concept.id] = concept.id
        alias_to_id[" ".join(concept.label.lower().split())] = concept.id
        for variant in concept.variants:
            alias_to_id[" ".join(variant.lower().split())] = concept.id

    new_links = _parse_propositions_payload(raw_cross_links, alias_to_id, force_cross_link=True)
    concept_ids = {c.id for c in base_ir.concepts}
    existing_pairs = {(p.from_concept, p.to_concept) for p in base_ir.propositions}

    merged = list(base_ir.propositions)
    for link in new_links:
        if link.from_concept not in concept_ids or link.to_concept not in concept_ids:
            continue
        if (link.from_concept, link.to_concept) in existing_pairs:
            continue
        existing_pairs.add((link.from_concept, link.to_concept))
        merged.append(link)

    return base_ir.model_copy(update={"propositions": merged})


def _needs_critic_refinement(
    report: NovakValidationReport,
    *,
    always_run_semantic_audit: bool,
    round_index: int,
) -> bool:
    """Decide whether another Stage 5 critic refinement round is warranted."""
    if not report.is_valid:
        return True
    # Only run a soft-warning Critic rewrite on round 0; reserve round 1+ strictly for hard errors
    # so balanced-tier generation never spends +10s chasing minor layout/warning nudges.
    if round_index == 0 and any(issue.code in ACTIONABLE_WARNING_CODES for issue in report.issues):
        return True
    if always_run_semantic_audit and round_index == 0:
        return True
    return False


def _quality_rank_key(report: NovakValidationReport) -> tuple[int, int, int, int]:
    """Comparable tuple where strictly larger means higher graph quality."""
    error_count = sum(1 for issue in report.issues if issue.severity == "error")
    warning_count = sum(1 for issue in report.issues if issue.severity == "warning")
    net_bonus = 1 if report.metrics.topology_class == "Net" else 0
    return (
        1 if report.is_valid else 0,
        net_bonus,
        -error_count * 10 - warning_count,
        report.score.total_score,
    )


def _parse_semantic_audit_patches(raw_patches: Any) -> list[SemanticAuditPatch]:
    """Coerce Stage 5a raw patch dicts into validated SemanticAuditPatch instances."""
    if not isinstance(raw_patches, list):
        return []
    parsed: list[SemanticAuditPatch] = []
    for item in raw_patches:
        if not isinstance(item, dict):
            continue
        raw_op = str(item.get("op") or "").strip().lower()
        if raw_op not in ("rephrase_edge", "flip_edge", "delete_edge", "rename_concept"):
            continue
        edge_index: int | None = None
        if item.get("edge_index") is not None:
            try:
                idx_val = int(item["edge_index"])
                if idx_val >= 1:
                    edge_index = idx_val
            except (TypeError, ValueError):
                edge_index = None
        raw_prop_type = item.get("proposition_type")
        prop_type: PropositionKind | None = (
            _coerce_prop_type(raw_prop_type) if raw_prop_type is not None else None
        )
        raw_node_type = item.get("new_node_type")
        node_type: ConceptNodeKind | None = (
            _coerce_node_type(raw_node_type) if raw_node_type is not None else None
        )
        parsed.append(
            SemanticAuditPatch(
                op=raw_op,  # type: ignore[arg-type]
                edge_index=edge_index,
                from_concept=str(item["from_concept"]).strip() if item.get("from_concept") else None,
                to_concept=str(item["to_concept"]).strip() if item.get("to_concept") else None,
                new_from_concept=(
                    str(item["new_from_concept"]).strip() if item.get("new_from_concept") else None
                ),
                new_linking_phrase=(
                    str(item["new_linking_phrase"]).strip() if item.get("new_linking_phrase") else None
                ),
                proposition_type=prop_type,
                concept_id=str(item["concept_id"]).strip() if item.get("concept_id") else None,
                new_label=str(item["new_label"]).strip() if item.get("new_label") else None,
                new_node_type=node_type,
                reason=str(item.get("reason") or "").strip(),
            )
        )
    return parsed


def _build_concept_alias_map(concepts: list[NovakConcept]) -> dict[str, str]:
    """Map concept ids, normalized labels, and variants to canonical concept ids."""
    alias_to_id: dict[str, str] = {}
    for concept in concepts:
        alias_to_id[concept.id] = concept.id
        alias_to_id[" ".join(concept.label.lower().split())] = concept.id
        for variant in concept.variants:
            alias_to_id[" ".join(variant.lower().split())] = concept.id
    return alias_to_id


def _locate_proposition_slot(
    slotted_props: list[tuple[int, NovakProposition]],
    patch: SemanticAuditPatch,
    alias_to_id: dict[str, str],
) -> int | None:
    """Locate the live list position matching patch.edge_index (1-based) or (from, to)."""
    src_id = _resolve_endpoint(patch.from_concept, alias_to_id) if patch.from_concept else ""
    tgt_id = _resolve_endpoint(patch.to_concept, alias_to_id) if patch.to_concept else ""

    if patch.edge_index is not None:
        for pos, (orig_idx, prop) in enumerate(slotted_props):
            if orig_idx == patch.edge_index:
                if (not src_id or prop.from_concept == src_id) and (
                    not tgt_id or prop.to_concept == tgt_id
                ):
                    return pos
        # Fallback: edge_index matched even if LLM transposed/omitted ids
        for pos, (orig_idx, _prop) in enumerate(slotted_props):
            if orig_idx == patch.edge_index:
                return pos

    if src_id and tgt_id:
        for pos, (_orig_idx, prop) in enumerate(slotted_props):
            if prop.from_concept == src_id and prop.to_concept == tgt_id:
                return pos
    return None


def _count_errors_and_actionable(report: NovakValidationReport) -> tuple[int, int]:
    """Count hard errors and actionable warnings for atomic patch safety checks."""
    errors = sum(1 for issue in report.issues if issue.severity == "error")
    actionable = sum(
        1
        for issue in report.issues
        if issue.severity == "warning" and issue.code in ACTIONABLE_WARNING_CODES
    )
    return errors, actionable


def apply_semantic_audit_patches(
    graph_ir: NovakGraphIR,
    base_report: NovakValidationReport,
    patches: list[SemanticAuditPatch],
    *,
    validator_config: ValidatorConfig,
) -> tuple[NovakGraphIR, NovakValidationReport, list[str]]:
    """
    Apply Stage 5a atomic patches one by one with deterministic anti-regression rollback.

    Each patch is validated immediately; any patch that introduces structural errors,
    breaks Net topology, or adds actionable warnings is rolled back while preserving
    all other safe patches.
    """
    if not patches:
        return graph_ir, base_report, []

    working_ir = graph_ir
    working_report = base_report
    slotted_props: list[tuple[int, NovakProposition]] = [
        (idx, prop) for idx, prop in enumerate(graph_ir.propositions, start=1)
    ]
    applied_summaries: list[str] = []

    for patch in patches:
        alias_to_id = _build_concept_alias_map(working_ir.concepts)
        concept_by_id = {c.id: c for c in working_ir.concepts}
        candidate_concepts = list(working_ir.concepts)
        candidate_slotted = list(slotted_props)
        change_desc = ""

        if patch.op == "rephrase_edge":
            pos = _locate_proposition_slot(candidate_slotted, patch, alias_to_id)
            new_phrase = normalize_linking_phrase(patch.new_linking_phrase or "")
            if pos is None or not new_phrase or new_phrase.lower() in BANNED_LINKING_PHRASES:
                continue
            orig_idx, old_prop = candidate_slotted[pos]
            updates: dict[str, Any] = {"linking_phrase": new_phrase}
            if patch.new_from_concept:
                resolved_new_from = _resolve_endpoint(patch.new_from_concept, alias_to_id)
                if resolved_new_from in concept_by_id and resolved_new_from != old_prop.to_concept:
                    updates["from_concept"] = resolved_new_from
            if patch.proposition_type is not None:
                updates["proposition_type"] = patch.proposition_type
            new_prop = old_prop.model_copy(update=updates)
            candidate_slotted[pos] = (orig_idx, new_prop)
            change_desc = (
                f"rephrase_edge({new_prop.from_concept}->{new_prop.to_concept}: "
                f"'{old_prop.linking_phrase}' -> '{new_phrase}')"
            )

        elif patch.op == "flip_edge":
            pos = _locate_proposition_slot(candidate_slotted, patch, alias_to_id)
            if pos is None:
                continue
            orig_idx, old_prop = candidate_slotted[pos]
            src_node = concept_by_id.get(old_prop.from_concept)
            tgt_node = concept_by_id.get(old_prop.to_concept)
            if src_node is None or tgt_node is None:
                continue
            # Do not blindly flip a downward backbone edge into an upward backbone edge.
            if not old_prop.is_cross_link and src_node.level < tgt_node.level:
                continue
            new_phrase = normalize_linking_phrase(patch.new_linking_phrase or old_prop.linking_phrase)
            if not new_phrase or new_phrase.lower() in BANNED_LINKING_PHRASES:
                continue
            updates = {
                "from_concept": old_prop.to_concept,
                "to_concept": old_prop.from_concept,
                "linking_phrase": new_phrase,
            }
            if patch.proposition_type is not None:
                updates["proposition_type"] = patch.proposition_type
            new_prop = old_prop.model_copy(update=updates)
            candidate_slotted[pos] = (orig_idx, new_prop)
            change_desc = (
                f"flip_edge({old_prop.from_concept}->{old_prop.to_concept} "
                f"=> {new_prop.from_concept}--{new_phrase}-->{new_prop.to_concept})"
            )

        elif patch.op == "delete_edge":
            pos = _locate_proposition_slot(candidate_slotted, patch, alias_to_id)
            if pos is None:
                continue
            _orig_idx, old_prop = candidate_slotted[pos]
            # Only permit deleting cross-links so backbone reachability is never broken.
            if not old_prop.is_cross_link:
                continue
            candidate_slotted.pop(pos)
            change_desc = (
                f"delete_edge({old_prop.from_concept}--{old_prop.linking_phrase}-->{old_prop.to_concept})"
            )

        elif patch.op == "rename_concept":
            cid = _resolve_endpoint(patch.concept_id, alias_to_id) if patch.concept_id else ""
            if not cid or cid not in concept_by_id:
                continue
            old_concept = concept_by_id[cid]
            new_label = _clean_concept_label(patch.new_label or old_concept.label)
            if not new_label:
                continue
            norm_new = " ".join(new_label.lower().split())
            if any(
                c.id != cid and " ".join(c.label.lower().split()) == norm_new
                for c in candidate_concepts
            ):
                continue
            updates = {"label": new_label}
            if patch.new_node_type is not None and old_concept.level > 0:
                updates["node_type"] = patch.new_node_type
            candidate_concepts = [
                c.model_copy(update=updates) if c.id == cid else c
                for c in candidate_concepts
            ]
            change_desc = f"rename_concept({cid}: '{old_concept.label}' -> '{new_label}')"

        else:
            continue

        candidate_ir = working_ir.model_copy(
            update={
                "concepts": candidate_concepts,
                "propositions": [prop for _, prop in candidate_slotted],
            }
        )
        candidate_report = validate_novak_graph(candidate_ir, config=validator_config)

        old_err, old_act = _count_errors_and_actionable(working_report)
        new_err, new_act = _count_errors_and_actionable(candidate_report)
        topology_regressed = (
            working_report.metrics.topology_class == "Net"
            and candidate_report.metrics.topology_class != "Net"
        )
        if new_err > old_err or new_act > old_act or topology_regressed:
            logger.info(
                "Rolling back unsafe Stage 5a patch %s (errors %d->%d, actionable %d->%d, topology %s->%s).",
                change_desc,
                old_err,
                new_err,
                old_act,
                new_act,
                working_report.metrics.topology_class,
                candidate_report.metrics.topology_class,
            )
            continue

        working_ir = candidate_ir
        working_report = candidate_report
        slotted_props = candidate_slotted
        reason_suffix = f" ({patch.reason})" if patch.reason else ""
        applied_summaries.append(f"{change_desc}{reason_suffix}")

    return working_ir, working_report, applied_summaries


async def run_novak_generation_pipeline(
    user_prompt: str,
    *,
    llm_caller: LLMStageCaller,
    language: str = "zh",
    reference_text: str | None = None,
    config: NovakPipelineConfig | None = None,
    event_emit: EventEmitter | None = None,
    cancel_event: asyncio.Event | None = None,
    model: str | None = None,
) -> NovakPipelineResult:
    """
    Execute the end-to-end 5-stage Novak LLM pipeline + deterministic compiler.

    Stages:
    1. Focus Analyzer -> FocusBrief + branch specs
    2. Parking Lot & Ranker -> 14-22 ranked concepts + parking lot
    3. Backbone Builder -> top-down hierarchical DAG propositions
    4. Cross-Link Synthesizer -> 2-4 cross-branch integrative links
    5. Critic & Refine (0..max_critic_rounds) -> targeted fix on validator diagnostics
    6. Compile -> M2 validate + fold + Sugiyama layout + MindGraph Canvas Spec + CXL
    """
    cfg = config or NovakPipelineConfig()
    verbatim_prompt = preserve_user_focus_question(user_prompt)
    resolved_lang = detect_prompt_language(verbatim_prompt, fallback=language or "zh")
    stage_total = 5
    stages_completed: list[str] = []
    repair_summaries: list[str] = []

    # Stage 1: Focus Analyzer
    await _emit_stage_progress(
        event_emit,
        stage_key="focus_analyzer",
        stage_index=1,
        stage_total=stage_total,
        topic=verbatim_prompt[:80],
        language=resolved_lang,
        model=model,
    )
    focus_data = await _invoke_json_stage(
        llm_caller,
        LLMStageRequest(
            stage_name="focus_analyzer",
            prompt=build_focus_analyzer_prompt(
                verbatim_prompt,
                language=resolved_lang,
                reference_text=reference_text,
            ),
            max_tokens=cfg.focus_max_tokens,
            temperature=0.3,
        ),
        max_retries=cfg.max_json_retries_per_stage,
        cancel_event=cancel_event,
    )
    brief, branch_specs = _parse_focus_stage(
        focus_data,
        user_prompt=verbatim_prompt,
        language=resolved_lang,
    )
    stages_completed.append("focus_analyzer")

    # Stage 2: Parking Lot & Hierarchy Ranker
    await _emit_stage_progress(
        event_emit,
        stage_key="parking_lot",
        stage_index=2,
        stage_total=stage_total,
        topic=brief.focus_question,
        language=brief.language,
        model=model,
    )
    parking_data = await _invoke_json_stage(
        llm_caller,
        LLMStageRequest(
            stage_name="parking_lot",
            prompt=build_parking_lot_prompt(
                brief,
                branch_specs,
                reference_text=reference_text,
            ),
            max_tokens=cfg.parking_lot_max_tokens,
            temperature=0.4,
        ),
        max_retries=cfg.max_json_retries_per_stage,
        cancel_event=cancel_event,
    )
    stage2_ir = sanitize_graph_ir(
        brief,
        parking_data.get("concepts"),
        [],
        raw_branch_order=parking_data.get("branch_order"),
        raw_parking_lot=parking_data.get("parking_lot"),
    )
    stages_completed.append("parking_lot")

    # Stage 3: Hierarchical Backbone Builder
    await _emit_stage_progress(
        event_emit,
        stage_key="backbone",
        stage_index=3,
        stage_total=stage_total,
        topic=brief.focus_question,
        language=brief.language,
        model=model,
    )
    backbone_data = await _invoke_json_stage(
        llm_caller,
        LLMStageRequest(
            stage_name="backbone",
            prompt=build_backbone_prompt(brief, stage2_ir.concepts),
            max_tokens=cfg.backbone_max_tokens,
            temperature=0.3,
        ),
        max_retries=cfg.max_json_retries_per_stage,
        cancel_event=cancel_event,
    )
    backbone_ir = sanitize_graph_ir(
        brief,
        [c.model_dump() for c in stage2_ir.concepts],
        backbone_data.get("propositions"),
        raw_branch_order=stage2_ir.branch_order,
        raw_parking_lot=stage2_ir.parking_lot,
    )
    stages_completed.append("backbone")

    # Stage 4: Cross-Link Synthesizer
    await _emit_stage_progress(
        event_emit,
        stage_key="cross_links",
        stage_index=4,
        stage_total=stage_total,
        topic=brief.focus_question,
        language=brief.language,
        model=model,
    )
    cross_data = await _invoke_json_stage(
        llm_caller,
        LLMStageRequest(
            stage_name="cross_links",
            prompt=build_cross_links_prompt(
                brief,
                backbone_ir.concepts,
                backbone_ir.branch_order,
                backbone_ir.propositions,
            ),
            max_tokens=cfg.cross_links_max_tokens,
            temperature=0.4,
        ),
        max_retries=cfg.max_json_retries_per_stage,
        cancel_event=cancel_event,
    )
    current_ir = _merge_cross_links(backbone_ir, cross_data.get("cross_links"))
    stages_completed.append("cross_links")

    # Stage 5: Deterministic Validator + Bounded Critic-Refine Loop
    best_ir = current_ir
    best_report = validate_novak_graph(best_ir, config=cfg.validator_config)
    critic_rounds_used = 0

    for round_idx in range(cfg.max_critic_rounds):
        if not _needs_critic_refinement(
            best_report,
            always_run_semantic_audit=cfg.always_run_semantic_audit,
            round_index=round_idx,
        ):
            break

        await _emit_stage_progress(
            event_emit,
            stage_key="critic_refine",
            stage_index=5,
            stage_total=stage_total,
            topic=brief.focus_question,
            language=brief.language,
            model=model,
        )
        critic_data = await _invoke_json_stage(
            llm_caller,
            LLMStageRequest(
                stage_name=f"critic_refine_r{round_idx + 1}",
                prompt=build_critic_refine_prompt(best_ir, best_report),
                max_tokens=cfg.critic_max_tokens,
                temperature=0.2,
            ),
            max_retries=cfg.max_json_retries_per_stage,
            cancel_event=cancel_event,
        )
        critic_rounds_used += 1
        stages_completed.append(f"critic_refine_r{round_idx + 1}")
        summary = str(critic_data.get("repair_summary") or "").strip()
        if summary:
            repair_summaries.append(summary)

        candidate_ir = sanitize_graph_ir(
            brief,
            critic_data.get("concepts") or [c.model_dump() for c in best_ir.concepts],
            critic_data.get("propositions") or [p.model_dump() for p in best_ir.propositions],
            raw_branch_order=critic_data.get("branch_order") or best_ir.branch_order,
            raw_parking_lot=critic_data.get("parking_lot") or best_ir.parking_lot,
        )
        candidate_report = validate_novak_graph(candidate_ir, config=cfg.validator_config)

        if _quality_rank_key(candidate_report) >= _quality_rank_key(best_report):
            best_ir = candidate_ir
            best_report = candidate_report
        else:
            logger.info(
                "Novak critic round %d did not improve quality rank; retaining prior IR.",
                round_idx + 1,
            )

    # Always-on lightweight Stage 5a: dedicated diff-only factual & causal audit.
    # Runs even after Critic because full-JSON structural repairs often miss subtle
    # 180-degree causal inversions or textbook misconceptions; adds only ~1.5-2.5s.
    fact_audit_ran = False
    fact_audit_patch_count = 0
    fact_audit_summary = ""
    if cfg.enable_fact_audit:
        await _emit_stage_progress(
            event_emit,
            stage_key="semantic_fact_audit",
            stage_index=5,
            stage_total=stage_total,
            topic=brief.focus_question,
            language=brief.language,
            model=model,
        )
        try:
            audit_data = await _invoke_json_stage(
                llm_caller,
                LLMStageRequest(
                    stage_name="semantic_fact_audit",
                    prompt=build_semantic_fact_audit_prompt(best_ir),
                    max_tokens=cfg.fact_audit_max_tokens,
                    temperature=0.1,
                ),
                max_retries=cfg.max_json_retries_per_stage,
                cancel_event=cancel_event,
            )
            fact_audit_ran = True
            stages_completed.append("semantic_fact_audit")
            fact_audit_summary = str(audit_data.get("audit_summary") or "").strip()
            raw_patches = audit_data.get("patches")
            parsed_patches = _parse_semantic_audit_patches(raw_patches)
            if parsed_patches:
                best_ir, best_report, applied = apply_semantic_audit_patches(
                    best_ir,
                    best_report,
                    parsed_patches,
                    validator_config=cfg.validator_config,
                )
                fact_audit_patch_count = len(applied)
                repair_summaries.extend(applied)
        except asyncio.CancelledError:
            raise
        except PASSTHROUGH_LLM_ERRORS:
            raise
        except Exception as exc:
            logger.warning(
                "Novak Stage 5a semantic_fact_audit failed (%s); retaining validated IR.",
                exc,
            )

    # Final deterministic compile: fold -> Sugiyama layout -> Canvas Spec + CXL
    await _emit_stage_progress(
        event_emit,
        stage_key="compile_layout",
        stage_index=5,
        stage_total=stage_total,
        topic=brief.focus_question,
        language=brief.language,
        model=model,
    )
    compiled = compile_novak_ir_to_mindgraph_spec(
        best_ir,
        validator_config=cfg.validator_config,
        layout_config=cfg.layout_config,
    )
    stages_completed.append("compile_layout")

    # Enrich novak_meta with pipeline provenance.
    novak_meta = compiled.canvas_spec.setdefault("novak_meta", {})
    novak_meta["criticRoundsUsed"] = critic_rounds_used
    novak_meta["stagesCompleted"] = list(stages_completed)
    novak_meta["repairSummaries"] = list(repair_summaries)
    novak_meta["originalQuery"] = brief.original_query
    novak_meta["targetGrade"] = brief.target_grade
    novak_meta["mustIncludeConcepts"] = list(brief.must_include_concepts)
    novak_meta["factAuditRan"] = fact_audit_ran
    novak_meta["factAuditPatchCount"] = fact_audit_patch_count
    if fact_audit_summary:
        novak_meta["factAuditSummary"] = fact_audit_summary

    return NovakPipelineResult(
        focus_brief=brief,
        graph_ir=best_ir,
        compiled=compiled,
        critic_rounds_used=critic_rounds_used,
        stages_completed=stages_completed,
        repair_summaries=repair_summaries,
    )
