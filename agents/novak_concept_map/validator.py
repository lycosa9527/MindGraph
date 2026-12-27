"""
Deterministic symbolic validator and Novak-Gowin scorer for Novak concept maps.

Uses NetworkX to enforce connectivity, hierarchical DAG monotonicity, concise
noun/verb phrasing, banned linking words, and Vossen et al. (2025) degree-based
anti-degeneration checks (preventing Spoke and Chain collapses).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

import networkx

from agents.novak_concept_map.schema import (
    NovakConcept,
    NovakGraphIR,
    NovakProposition,
    NovakScoreSummary,
    NovakValidationReport,
    TopologyClass,
    ValidationIssue,
    VossenTopologyMetrics,
)

_SENTENCE_PUNCT_RE = re.compile(r"[。！？?!；;]|(?<!\d)\.(?!\d)(?=\s|$)")
_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
_COMPACT_STRIP_RE = re.compile(r"[\s《》〈〉「」『』“”\"'‘’()（）\[\]【】,，、。：:·\-—]+")

_EXAMPLE_PHRASE_EXACT: frozenset[str] = frozenset(
    {
        "例如",
        "如",
        "比如",
        "举例",
        "实例",
        "示例",
        "典型例证",
        "典型例子",
        "e.g.",
        "e.g",
        "eg",
        "for example",
        "such as",
    }
)
_PLACEHOLDER_EXAMPLE_ZH_SUFFIX_RE = re.compile(
    r"(?:实例|示例|案例|案例分析|例题|例句|例句对比|事例|举例|样题|应用题|模型求解|建模求解|"
    r"对比示例|辨析实例|示意图|对比图|分布图|结构图|流程图|总反应式|反应式)$"
)
_PLACEHOLDER_EXAMPLE_ZH_PREFIX_RE = re.compile(
    r"^(?:具体|典型|常见|实际|若干|一般)(?:案例|实例|示例|事例|事件|例句|场景|情境|矛盾|应用|问题|题型)"
)
_PLACEHOLDER_EXAMPLE_EN_RE = re.compile(
    r"(?:\b(?:example|examples|case study|instance|sample|illustration)\s*\d*$|"
    r"^(?:typical|specific|concrete|real[- ]world|common)\s+(?:example|case|instance|sentence|scenario)s?\b)",
    re.IGNORECASE,
)
_PLACEHOLDER_EXEMPT_LABELS: frozenset[str] = frozenset({"具体问题具体分析"})

_ABSTRACT_JARGON_TOKENS: tuple[str, ...] = (
    "体系",
    "机制",
    "整合",
    "建构",
    "框架",
    "耦合",
    "闭环",
    "维度",
    "范式",
    "视角",
    "互构",
    "位阶",
    "同源性",
    "冗余路径",
)

BANNED_LINKING_PHRASES: frozenset[str] = frozenset(
    {
        "有关",
        "相关",
        "有关系",
        "联系",
        "关系",
        "和",
        "与",
        "以及",
        "的",
        "and",
        "or",
        "related to",
        "relates to",
        "associated with",
        "connected to",
        "about",
        "with respect to",
    }
)


@dataclass(frozen=True)
class ValidatorConfig:
    """Configurable structural and pedagogical thresholds."""

    min_concepts_hard: int = 6
    max_concepts_hard: int = 34
    min_concepts_recommended: int = 12
    max_concepts_recommended: int = 28
    max_concept_cjk_chars: int = 16
    max_concept_latin_words: int = 7
    max_phrase_cjk_chars: int = 14
    max_phrase_latin_words: int = 7
    min_hierarchy_depth: int = 3
    min_cross_links: int = 1
    max_cross_links_recommended: int = 4
    max_concepts_per_level: int = 8
    max_single_branch_share: float = 0.65
    min_dynamic_ratio: float = 0.40
    min_examples_recommended: int = 1
    max_jargon_primary: int = 0
    max_jargon_middle: int = 2
    max_jargon_high: int = 3


def _normalize_key(text: str) -> str:
    """Case-folded whitespace-collapsed comparison key."""
    return " ".join(text.strip().lower().split())


def _normalize_compact(text: str) -> str:
    """Punctuation-and-space stripped lowercase key for fuzzy term coverage checks."""
    return _COMPACT_STRIP_RE.sub("", text.strip().lower())


def _is_example_linking_phrase(phrase: str) -> bool:
    """Return True when a linking phrase introduces concrete examples."""
    norm = _normalize_key(phrase)
    if norm in _EXAMPLE_PHRASE_EXACT:
        return True
    return norm.startswith(("例如", "比如", "e.g.", "for example", "such as"))


def _is_placeholder_example_label(label: str) -> bool:
    """Detect meta-placeholder example labels such as 'AA判定实例' or '典型例句对比'."""
    cleaned = " ".join(label.strip().split())
    if not cleaned or cleaned in _PLACEHOLDER_EXEMPT_LABELS:
        return False
    if _PLACEHOLDER_EXAMPLE_ZH_SUFFIX_RE.search(cleaned):
        return True
    if _PLACEHOLDER_EXAMPLE_ZH_PREFIX_RE.search(cleaned):
        return True
    if _PLACEHOLDER_EXAMPLE_EN_RE.search(cleaned):
        return True
    return False


def _is_cjk_dominant(text: str) -> bool:
    """Return True when CJK characters make up at least a third of non-space chars."""
    non_space = [char for char in text if not char.isspace()]
    if not non_space:
        return False
    cjk_count = sum(1 for char in non_space if _CJK_CHAR_RE.match(char))
    return cjk_count * 3 >= len(non_space)


def _count_latin_words(text: str) -> int:
    """Count whitespace-separated tokens for non-CJK text."""
    return len([token for token in text.strip().split() if token])


def _count_cjk_length(text: str) -> int:
    """Count non-whitespace characters for CJK text."""
    return len([char for char in text if not char.isspace()])


def _percentile(sorted_values: list[int], fraction: float) -> float:
    """Compute linear-interpolated percentile on a non-empty sorted list."""
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    position = (len(sorted_values) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(sorted_values[lower])
    weight = position - lower
    return sorted_values[lower] * (1.0 - weight) + sorted_values[upper] * weight


def _check_concepts(
    concepts: list[NovakConcept],
    cfg: ValidatorConfig,
    issues: list[ValidationIssue],
) -> dict[str, NovakConcept]:
    """Validate concept uniqueness, root count, and concise phrase bounds."""
    concept_map: dict[str, NovakConcept] = {}
    seen_labels: dict[str, str] = {}

    for concept in concepts:
        if concept.id in concept_map:
            issues.append(
                ValidationIssue(
                    code="DUPLICATE_CONCEPT_ID",
                    severity="error",
                    message=f"Duplicate concept id '{concept.id}'.",
                    target_ids=[concept.id],
                )
            )
            continue
        concept_map[concept.id] = concept

        norm_label = _normalize_key(concept.label)
        if norm_label in seen_labels:
            issues.append(
                ValidationIssue(
                    code="DUPLICATE_CONCEPT_LABEL",
                    severity="error",
                    message=(
                        f"Concept label '{concept.label}' appears more than once "
                        f"({seen_labels[norm_label]}, {concept.id})."
                    ),
                    target_ids=[seen_labels[norm_label], concept.id],
                )
            )
        else:
            seen_labels[norm_label] = concept.id

        if _SENTENCE_PUNCT_RE.search(concept.label):
            issues.append(
                ValidationIssue(
                    code="CONCEPT_CONTAINS_SENTENCE_PUNCT",
                    severity="error",
                    message=f"Concept '{concept.label}' looks like a sentence rather than a concise phrase.",
                    target_ids=[concept.id],
                )
            )

        if _is_cjk_dominant(concept.label):
            if _count_cjk_length(concept.label) > cfg.max_concept_cjk_chars:
                issues.append(
                    ValidationIssue(
                        code="CONCEPT_TOO_LONG",
                        severity="error",
                        message=(
                            f"Concept '{concept.label}' exceeds {cfg.max_concept_cjk_chars} characters; "
                            "shorten to a concise noun phrase."
                        ),
                        target_ids=[concept.id],
                    )
                )
        elif _count_latin_words(concept.label) > cfg.max_concept_latin_words:
            issues.append(
                ValidationIssue(
                    code="CONCEPT_TOO_LONG",
                    severity="error",
                    message=(
                        f"Concept '{concept.label}' exceeds {cfg.max_concept_latin_words} words; "
                        "shorten to a concise noun phrase."
                    ),
                    target_ids=[concept.id],
                )
            )

    root_concepts = [concept for concept in concept_map.values() if concept.level == 0]
    if len(root_concepts) != 1:
        issues.append(
            ValidationIssue(
                code="INVALID_ROOT_COUNT",
                severity="error",
                message=f"Expected exactly 1 Level-0 root concept, found {len(root_concepts)}.",
                target_ids=[concept.id for concept in root_concepts],
            )
        )

    concept_count = len(concept_map)
    if concept_count < cfg.min_concepts_hard:
        issues.append(
            ValidationIssue(
                code="TOO_FEW_CONCEPTS",
                severity="error",
                message=f"Only {concept_count} concepts; need at least {cfg.min_concepts_hard}.",
            )
        )
    elif concept_count < cfg.min_concepts_recommended:
        issues.append(
            ValidationIssue(
                code="CONCEPT_COUNT_BELOW_TARGET",
                severity="warning",
                message=(
                    f"Concept count ({concept_count}) is below the recommended range "
                    f"[{cfg.min_concepts_recommended}, {cfg.max_concepts_recommended}]."
                ),
            )
        )

    if concept_count > cfg.max_concepts_hard:
        issues.append(
            ValidationIssue(
                code="TOO_MANY_CONCEPTS",
                severity="error",
                message=f"{concept_count} concepts exceeds hard limit {cfg.max_concepts_hard}.",
            )
        )
    elif concept_count > cfg.max_concepts_recommended:
        issues.append(
            ValidationIssue(
                code="CONCEPT_COUNT_ABOVE_TARGET",
                severity="warning",
                message=(
                    f"Concept count ({concept_count}) exceeds the recommended upper bound "
                    f"{cfg.max_concepts_recommended}."
                ),
            )
        )

    return concept_map


def _check_propositions(
    propositions: list[NovakProposition],
    concept_map: dict[str, NovakConcept],
    cfg: ValidatorConfig,
    issues: list[ValidationIssue],
) -> tuple[list[NovakProposition], int]:
    """Validate proposition endpoints, linking phrase quality, and level monotonicity."""
    valid_propositions: list[NovakProposition] = []

    for idx, prop in enumerate(propositions):
        prop_ref = prop.id or f"prop-{idx + 1}"
        if prop.from_concept not in concept_map or prop.to_concept not in concept_map:
            issues.append(
                ValidationIssue(
                    code="DANGLING_PROPOSITION_ENDPOINT",
                    severity="error",
                    message=(
                        f"Proposition {prop_ref} references unknown concept "
                        f"('{prop.from_concept}' -> '{prop.to_concept}')."
                    ),
                    target_ids=[prop.from_concept, prop.to_concept],
                )
            )
            continue

        if prop.from_concept == prop.to_concept:
            issues.append(
                ValidationIssue(
                    code="SELF_LOOP_PROPOSITION",
                    severity="error",
                    message=f"Proposition {prop_ref} forms a self-loop on '{prop.from_concept}'.",
                    target_ids=[prop.from_concept],
                )
            )
            continue

        phrase = prop.linking_phrase.strip()
        if not phrase:
            issues.append(
                ValidationIssue(
                    code="EMPTY_LINKING_PHRASE",
                    severity="error",
                    message=f"Proposition {prop_ref} has an empty linking phrase.",
                    target_ids=[prop.from_concept, prop.to_concept],
                )
            )
            continue

        norm_phrase = _normalize_key(phrase)
        if norm_phrase in BANNED_LINKING_PHRASES:
            issues.append(
                ValidationIssue(
                    code="BANNED_LINKING_PHRASE",
                    severity="error",
                    message=(
                        f"Linking phrase '{phrase}' in {prop_ref} is too vague; "
                        "use a specific verb or causal/structural predicate."
                    ),
                    target_ids=[prop.from_concept, prop.to_concept],
                )
            )
            continue

        if _is_cjk_dominant(phrase):
            if _count_cjk_length(phrase) > cfg.max_phrase_cjk_chars:
                issues.append(
                    ValidationIssue(
                        code="LINKING_PHRASE_TOO_LONG",
                        severity="warning",
                        message=f"Linking phrase '{phrase}' is longer than {cfg.max_phrase_cjk_chars} characters.",
                        target_ids=[prop.from_concept, prop.to_concept],
                    )
                )
        elif _count_latin_words(phrase) > cfg.max_phrase_latin_words:
            issues.append(
                ValidationIssue(
                    code="LINKING_PHRASE_TOO_LONG",
                    severity="warning",
                    message=f"Linking phrase '{phrase}' is longer than {cfg.max_phrase_latin_words} words.",
                    target_ids=[prop.from_concept, prop.to_concept],
                )
            )

        src = concept_map[prop.from_concept]
        tgt = concept_map[prop.to_concept]

        if not prop.is_cross_link:
            if prop.layout_hint == "horizontal_chain":
                if src.level != tgt.level:
                    issues.append(
                        ValidationIssue(
                            code="HORIZONTAL_CHAIN_LEVEL_MISMATCH",
                            severity="warning",
                            message=(
                                f"Horizontal chain {prop_ref} connects level {src.level} "
                                f"to level {tgt.level}."
                            ),
                            target_ids=[src.id, tgt.id],
                        )
                    )
            elif src.level >= tgt.level:
                issues.append(
                    ValidationIssue(
                        code="BACKBONE_LEVEL_REVERSAL",
                        severity="error",
                        message=(
                            f"Backbone proposition {prop_ref} ('{src.label}' L{src.level} -> "
                            f"'{tgt.label}' L{tgt.level}) must point strictly downward or be marked "
                            "is_cross_link=True / layout_hint='horizontal_chain'."
                        ),
                        target_ids=[src.id, tgt.id],
                    )
                )

        valid_propositions.append(prop)

    in_degree: dict[str, int] = {}
    for prop in valid_propositions:
        in_degree[prop.to_concept] = in_degree.get(prop.to_concept, 0) + 1

    cross_link_count = 0
    for prop in valid_propositions:
        src = concept_map[prop.from_concept]
        tgt = concept_map[prop.to_concept]
        is_structural_cross = (
            prop.layout_hint != "horizontal_chain"
            and src.branch_group != tgt.branch_group
            and src.branch_group != "root"
            and tgt.branch_group != "root"
            and src.level > 0
            and tgt.level > 0
            and (src.level >= tgt.level or in_degree.get(tgt.id, 0) >= 2)
        )
        if prop.is_cross_link or is_structural_cross:
            cross_link_count += 1

    return valid_propositions, cross_link_count


def _classify_topology(
    undirected: networkx.Graph,
    hierarchy_depth: int,
    degrees: list[int],
    issues: list[ValidationIssue],
) -> TopologyClass:
    """Classify map topology into Fragmented, Spoke, Chain, or Net (Vossen / Kinchin)."""
    concept_count = undirected.number_of_nodes()
    if concept_count == 0:
        return "Fragmented"

    components = list(networkx.connected_components(undirected))
    if len(components) > 1:
        isolated = [node_id for node_id, deg in undirected.degree() if deg == 0]
        issues.append(
            ValidationIssue(
                code="DISCONNECTED_GRAPH",
                severity="error",
                message=(
                    f"Concept map has {len(components)} disconnected components"
                    + (f" (isolated nodes: {', '.join(isolated)})" if isolated else "")
                    + "."
                ),
                target_ids=isolated,
            )
        )
        return "Fragmented"

    if not degrees:
        return "Fragmented"

    max_degree = max(degrees)
    edge_count = undirected.number_of_edges()

    if concept_count >= 6:
        leaf_count = sum(1 for deg in degrees if deg <= 1)
        is_hub_dominated = edge_count > 0 and max_degree >= 0.75 * edge_count and leaf_count >= 0.75 * concept_count
        if hierarchy_depth <= 2 or is_hub_dominated:
            issues.append(
                ValidationIssue(
                    code="SPOKE_DEGENERATION",
                    severity="error",
                    message=(
                        "Topology collapsed into a flat Spoke (radial hub) map; "
                        "add deeper subordinate hierarchy levels and inter-branch links."
                    ),
                )
            )
            return "Spoke"

        branching_nodes = sum(1 for deg in degrees if deg >= 3)
        if max_degree <= 2 or (hierarchy_depth >= 4 and branching_nodes == 0):
            issues.append(
                ValidationIssue(
                    code="CHAIN_DEGENERATION",
                    severity="error",
                    message=(
                        "Topology collapsed into a linear Chain with no branching; "
                        "expand multiple parallel branches and cross-links."
                    ),
                )
            )
            return "Chain"

    return "Net"


def validate_novak_graph(
    graph_ir: NovakGraphIR,
    config: ValidatorConfig | None = None,
) -> NovakValidationReport:
    """Run deterministic NetworkX, Vossen topology, and Novak-Gowin validation."""
    cfg = config or ValidatorConfig()
    issues: list[ValidationIssue] = []

    concept_map = _check_concepts(graph_ir.concepts, cfg, issues)
    valid_propositions, cross_link_count = _check_propositions(
        graph_ir.propositions,
        concept_map,
        cfg,
        issues,
    )

    undirected = networkx.Graph()
    backbone_dag = networkx.DiGraph()
    full_directed = networkx.DiGraph()
    for concept_id in concept_map:
        undirected.add_node(concept_id)
        backbone_dag.add_node(concept_id)
        full_directed.add_node(concept_id)

    chain_nodes: set[str] = set()
    for prop in valid_propositions:
        undirected.add_edge(prop.from_concept, prop.to_concept)
        full_directed.add_edge(prop.from_concept, prop.to_concept)
        if prop.layout_hint == "horizontal_chain":
            chain_nodes.add(prop.from_concept)
            chain_nodes.add(prop.to_concept)
        if not prop.is_cross_link:
            backbone_dag.add_edge(prop.from_concept, prop.to_concept)

    if not networkx.is_directed_acyclic_graph(backbone_dag):
        cycle_nodes: list[str] = []
        try:
            cycle_edges = networkx.find_cycle(backbone_dag)
            cycle_nodes = sorted({node for edge in cycle_edges for node in edge})
        except networkx.NetworkXNoCycle:
            cycle_nodes = []
        issues.append(
            ValidationIssue(
                code="BACKBONE_CYCLE",
                severity="error",
                message=(
                    "Non-cross-link backbone contains a cycle; break the cycle or "
                    "mark feedback edges with is_cross_link=True."
                ),
                target_ids=cycle_nodes,
            )
        )

    # Directed reachability from root: every concept must be reachable downward from the
    # Level-0 root (prevents floating Level-1 subtrees detached from root like #49).
    root_id = graph_ir.resolved_root_id()
    if root_id and root_id in full_directed and len(concept_map) >= 2:
        reachable = networkx.descendants(full_directed, root_id) | {root_id}
        unreachable = sorted(cid for cid in concept_map if cid not in reachable)
        if unreachable:
            issues.append(
                ValidationIssue(
                    code="UNREACHABLE_FROM_ROOT",
                    severity="error",
                    message=(
                        f"Concept(s) {', '.join(unreachable)} cannot be reached from root '{root_id}' "
                        "along directed edges; connect top-level branch heads directly from root."
                    ),
                    target_ids=unreachable,
                )
            )

    # Structural morphology guards: empty top-level stubs, overwide pancake rows, branch hoarding.
    lvl1_concepts = [c for c in concept_map.values() if c.level == 1]
    if len(concept_map) >= 10 and len(lvl1_concepts) >= 3:
        empty_lvl1 = [
            c.id
            for c in lvl1_concepts
            if c.id not in chain_nodes and full_directed.out_degree(c.id) == 0
        ]
        if empty_lvl1:
            issues.append(
                ValidationIssue(
                    code="EMPTY_TOP_BRANCH",
                    severity="warning",
                    message=(
                        f"Level-1 branch concept(s) {', '.join(empty_lvl1)} have no outgoing subordinate "
                        "concepts; expand each top branch downward or merge empty stubs."
                    ),
                    target_ids=empty_lvl1,
                )
            )

    level_buckets: dict[int, list[str]] = {}
    branch_buckets: dict[str, list[str]] = {}
    for c in concept_map.values():
        level_buckets.setdefault(c.level, []).append(c.id)
        if c.level > 0 and c.branch_group and c.branch_group != "root":
            branch_buckets.setdefault(c.branch_group, []).append(c.id)

    for lvl, cids in sorted(level_buckets.items()):
        if lvl >= 1 and len(cids) > cfg.max_concepts_per_level:
            issues.append(
                ValidationIssue(
                    code="OVERWIDE_ROW",
                    severity="warning",
                    message=(
                        f"Level {lvl} crowds {len(cids)} concepts onto one horizontal row "
                        f"(recommended <= {cfg.max_concepts_per_level}); redistribute into levels "
                        f"{lvl} and {lvl + 1} for a balanced Novak pyramid."
                    ),
                    target_ids=cids,
                )
            )

    non_root_count = max(1, len(concept_map) - 1)
    if len(concept_map) >= 12 and len(branch_buckets) >= 3:
        dominant_group, dominant_ids = max(branch_buckets.items(), key=lambda kv: len(kv[1]))
        if len(dominant_ids) / non_root_count > cfg.max_single_branch_share:
            issues.append(
                ValidationIssue(
                    code="BRANCH_IMBALANCE",
                    severity="warning",
                    message=(
                        f"Branch '{dominant_group}' holds {len(dominant_ids)}/{non_root_count} non-root "
                        "concepts; rebalance subordinate concepts across top branches."
                    ),
                    target_ids=dominant_ids,
                )
            )

    distinct_levels = {concept.level for concept in concept_map.values()}
    hierarchy_depth = len(distinct_levels)
    if concept_map and hierarchy_depth < cfg.min_hierarchy_depth:
        issues.append(
            ValidationIssue(
                code="SHALLOW_HIERARCHY",
                severity="warning",
                message=(
                    f"Hierarchy has only {hierarchy_depth} level(s); "
                    f"target at least {cfg.min_hierarchy_depth} distinct levels."
                ),
            )
        )

    degrees = sorted(int(deg) for _, deg in undirected.degree())
    mean_degree = sum(degrees) / len(degrees) if degrees else 0.0
    variance = (
        sum((deg - mean_degree) ** 2 for deg in degrees) / len(degrees)
        if degrees
        else 0.0
    )
    std_degree = math.sqrt(variance)
    q3_degree = _percentile(degrees, 0.75)
    max_degree = max(degrees) if degrees else 0

    topology_class = _classify_topology(undirected, hierarchy_depth, degrees, issues)

    dynamic_count = sum(1 for prop in valid_propositions if prop.proposition_type == "dynamic")
    dynamic_ratio = dynamic_count / len(valid_propositions) if valid_propositions else 0.0

    if cross_link_count < cfg.min_cross_links:
        issues.append(
            ValidationIssue(
                code="TOO_FEW_CROSS_LINKS",
                severity="warning",
                message=(
                    f"Found {cross_link_count} cross-link(s); add at least {cfg.min_cross_links} "
                    "meaningful cross-branch proposition(s)."
                ),
            )
        )
    elif cross_link_count > cfg.max_cross_links_recommended:
        issues.append(
            ValidationIssue(
                code="TOO_MANY_CROSS_LINKS",
                severity="warning",
                message=(
                    f"Found {cross_link_count} cross-links (recommended <= {cfg.max_cross_links_recommended}); "
                    "keep only the 2-4 highest-value cross-branch links to prevent tangled crossings."
                ),
            )
        )

    if valid_propositions and dynamic_ratio < cfg.min_dynamic_ratio:
        issues.append(
            ValidationIssue(
                code="LOW_DYNAMIC_PROPOSITION_RATIO",
                severity="warning",
                message=(
                    f"Dynamic proposition ratio is {dynamic_ratio:.0%}; "
                    f"aim for at least {cfg.min_dynamic_ratio:.0%} causal/process predicates."
                ),
            )
        )

    example_count = sum(1 for concept in concept_map.values() if concept.node_type == "example")
    example_target_ids: set[str] = {
        concept.id for concept in concept_map.values() if concept.node_type == "example"
    }
    has_example_edge = False
    for prop in valid_propositions:
        if _is_example_linking_phrase(prop.linking_phrase):
            has_example_edge = True
            example_target_ids.add(prop.to_concept)

    # Guard 1: Ban meta-placeholder example labels ("AA判定实例", "典型例句对比", etc.).
    placeholder_ids: list[str] = []
    placeholder_labels: list[str] = []
    for cid in sorted(example_target_ids):
        concept = concept_map.get(cid)
        if concept is not None and _is_placeholder_example_label(concept.label):
            placeholder_ids.append(cid)
            placeholder_labels.append(f"{cid}='{concept.label}'")
    if placeholder_ids:
        issues.append(
            ValidationIssue(
                code="PLACEHOLDER_EXAMPLE",
                severity="error",
                message=(
                    f"Meta-placeholder example label(s) detected: {', '.join(placeholder_labels)}; "
                    "replace each with a real, concrete subject-specific example (formula, object, "
                    "real English phrase/sentence, historical event, or textbook specimen)."
                ),
                target_ids=placeholder_ids,
            )
        )

    # Guard 2: Encourage at least one concrete example on full-sized maps.
    if (
        len(concept_map) >= cfg.min_concepts_recommended
        and cfg.min_examples_recommended > 0
        and example_count == 0
        and not has_example_edge
    ):
        issues.append(
            ValidationIssue(
                code="MISSING_EXAMPLES",
                severity="warning",
                message=(
                    "Concept map has 0 concrete example nodes; add 1-2 real, grade-appropriate "
                    "examples (node_type='example') linked via '例如'/'e.g.'."
                ),
            )
        )

    # Guard 3: Ensure focus-question / curriculum core concepts extracted by Stage 1 are retained.
    if graph_ir.must_include_concepts and concept_map:
        normalized_haystack = [
            _normalize_compact(text)
            for concept in concept_map.values()
            for text in (concept.label, *concept.variants)
            if text
        ]
        missing_terms: list[str] = []
        for raw_term in graph_ir.must_include_concepts:
            term = raw_term.strip()
            compact_term = _normalize_compact(term)
            if not compact_term:
                continue
            if len(compact_term) == 1 and _is_cjk_dominant(compact_term):
                continue
            if not any(compact_term in hay for hay in normalized_haystack):
                missing_terms.append(term)
        if missing_terms:
            issues.append(
                ValidationIssue(
                    code="MISSING_FOCUS_KEY_CONCEPT",
                    severity="warning",
                    message=(
                        f"Required focus-question/curriculum concept(s) omitted or over-abstracted: "
                        f"{', '.join(missing_terms)}; restore them explicitly as concept nodes."
                    ),
                )
            )

    # Guard 4: Limit abstract academic meta-jargon wrappers in K-12 maps (exempting focus words).
    if graph_ir.target_grade in ("primary", "middle", "high") and concept_map:
        grade_limit_map = {
            "primary": cfg.max_jargon_primary,
            "middle": cfg.max_jargon_middle,
            "high": cfg.max_jargon_high,
        }
        allowed_jargon = grade_limit_map[graph_ir.target_grade]
        focus_text = graph_ir.focus_question or ""
        active_tokens = [tok for tok in _ABSTRACT_JARGON_TOKENS if tok not in focus_text]
        jargon_hits: list[tuple[str, str]] = []
        for concept in concept_map.values():
            if any(tok in concept.label for tok in active_tokens):
                jargon_hits.append((concept.id, concept.label))
        if len(jargon_hits) > allowed_jargon:
            sample_labels = ", ".join(f"{cid}='{lbl}'" for cid, lbl in jargon_hits[:6])
            issues.append(
                ValidationIssue(
                    code="EXCESSIVE_ABSTRACT_JARGON",
                    severity="warning",
                    message=(
                        f"Found {len(jargon_hits)} abstract academic-jargon concept(s) for grade "
                        f"'{graph_ir.target_grade}' (limit <= {allowed_jargon}): {sample_labels}; "
                        "replace abstract wrappers (体系/机制/框架/整合/耦合/维度) with plain textbook terms."
                    ),
                    target_ids=[cid for cid, _ in jargon_hits],
                )
            )

    proposition_score = len(valid_propositions)
    hierarchy_score = max(0, hierarchy_depth - 1) * 5
    # Cap cross-link points at max_cross_links_recommended (default 4 -> 40 pts) so
    # excessive spiderweb cross-links cannot inflate Novak score over clean layouts.
    cross_link_score = min(cross_link_count, cfg.max_cross_links_recommended) * 10
    example_score = example_count
    total_score = proposition_score + hierarchy_score + cross_link_score + example_score

    metrics = VossenTopologyMetrics(
        concept_count=len(concept_map),
        proposition_count=len(valid_propositions),
        hierarchy_depth=hierarchy_depth,
        mean_degree=round(mean_degree, 3),
        std_degree=round(std_degree, 3),
        q3_degree=round(q3_degree, 3),
        max_degree=max_degree,
        cross_link_count=cross_link_count,
        dynamic_proposition_ratio=round(dynamic_ratio, 3),
        topology_class=topology_class,
    )
    score = NovakScoreSummary(
        proposition_score=proposition_score,
        hierarchy_score=hierarchy_score,
        cross_link_score=cross_link_score,
        example_score=example_score,
        total_score=total_score,
    )

    is_valid = all(issue.severity != "error" for issue in issues)
    return NovakValidationReport(
        is_valid=is_valid,
        issues=issues,
        metrics=metrics,
        score=score,
    )
