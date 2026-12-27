"""
Conversational incremental editor for Novak hierarchical concept maps.

Supports natural-language edits over an existing MindGraph Canvas Persist Spec:
- Add / delete / rename concept nodes
- Add / delete / rename directed propositions (edges + borderless linking phrases)
- Expand around any target or selected concept node with exactly 3 mutually
  interrelated, focus-question-aligned concepts placed in collision-free space.

Untouched canvas nodes remain at their current positions and preserve theme styling.
"""

from __future__ import annotations

import copy
import json
import logging
import re
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from agents.core.json_parser import extract_json_from_response
from agents.core.llm_spec_stream import JSON_OBJECT_RESPONSE_FORMAT, dispatch_llm_chat
from agents.novak_concept_map.chat_edit_geometry import (
    RectBox,
    TriadSpec,
    estimate_concept_size,
    estimate_phrase_size,
    extract_existing_boxes,
    place_expanded_triad,
    place_linking_phrase_between,
    place_single_concept,
)
from agents.novak_concept_map.mindgraph_adapter import (
    CONCEPT_NODE_STYLE,
    UNIFIED_EDGE_STYLE,
)
from agents.novak_concept_map.pipeline import (
    LLMStageCaller,
    LLMStageRequest,
    detect_prompt_language,
    normalize_linking_phrase,
)
from agents.novak_concept_map.prompts import is_zh_language
from services.utils.error_types import JSON_PARSE_ERRORS

logger = logging.getLogger(__name__)

_FOCUS_PREFIX_RE = re.compile(r"^(?:焦点问题|焦點問題|focus\s+question)\s*[:：]\s*", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")
_PRONOUN_TARGET_RE = re.compile(
    r"^(?:这个节点|该节点|此节点|当前节点|选中节点|这个|它|当前选中|this\s+node|selected\s+node|this|it)$",
    re.IGNORECASE,
)


@dataclass
class ChatEditSummary:
    """Structured diff summary returned to the canvas UI after applying edits."""

    added_node_ids: list[str] = field(default_factory=list)
    deleted_node_ids: list[str] = field(default_factory=list)
    updated_node_ids: list[str] = field(default_factory=list)
    added_connection_ids: list[str] = field(default_factory=list)
    deleted_connection_ids: list[str] = field(default_factory=list)
    expanded_anchor_id: str | None = None
    applied_ops: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize summary to a JSON-friendly dictionary."""
        return {
            "added_node_ids": list(self.added_node_ids),
            "deleted_node_ids": list(self.deleted_node_ids),
            "updated_node_ids": list(self.updated_node_ids),
            "added_connection_ids": list(self.added_connection_ids),
            "deleted_connection_ids": list(self.deleted_connection_ids),
            "expanded_anchor_id": self.expanded_anchor_id,
            "applied_ops": list(self.applied_ops),
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class NovakChatEditResult:
    """Outcome of a single conversational concept-map edit turn."""

    success: bool
    mutated: bool
    reply: str
    spec: dict[str, Any]
    summary: ChatEditSummary
    clarify_choices: list[dict[str, Any]] = field(default_factory=list)


def _norm_text(value: str) -> str:
    """Normalize labels for fuzzy matching without losing CJK characters."""
    cleaned = _WHITESPACE_RE.sub("", value or "").strip().lower()
    return cleaned.strip("「」『』“”\"'《》【】()")


def _strip_focus_prefix(text: str) -> str:
    return _FOCUS_PREFIX_RE.sub("", (text or "").strip()).strip()


def _format_focus_label(question: str, language: str) -> str:
    cleaned = _strip_focus_prefix(question)
    prefix = "焦点问题：" if is_zh_language(language) else "Focus question: "
    return f"{prefix}{cleaned}" if cleaned else prefix.rstrip()


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _is_focus_node(node: dict[str, Any]) -> bool:
    data = _as_dict(node.get("data"))
    return (
        str(node.get("id") or "") in ("focus-question", "topic")
        or str(node.get("type") or "") in ("topic", "center")
        or data.get("novakRole") == "focus_question"
    )


def _is_phrase_node(node: dict[str, Any]) -> bool:
    data = _as_dict(node.get("data"))
    return str(node.get("type") or "") == "linking_phrase" or data.get("novakRole") == "linking_phrase"


def _is_concept_node(node: dict[str, Any]) -> bool:
    if str(node.get("type") or "") == "boundary":
        return False
    return not _is_focus_node(node) and not _is_phrase_node(node)


def _new_id(prefix: str, existing: set[str]) -> str:
    while True:
        cand = f"{prefix}-{uuid.uuid4().hex[:8]}"
        if cand not in existing:
            existing.add(cand)
            return cand


def _extract_propositions(
    nodes: list[dict[str, Any]],
    connections: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Reconstruct readable Novak propositions from bipartite nodes + connections."""
    by_id = {str(n.get("id") or ""): n for n in nodes if n.get("id")}
    in_map: dict[str, list[str]] = defaultdict(list)
    out_map: dict[str, list[str]] = defaultdict(list)
    direct_links: list[dict[str, Any]] = []

    for conn in connections:
        src = str(conn.get("source") or "")
        tgt = str(conn.get("target") or "")
        if src not in by_id or tgt not in by_id:
            continue
        src_node = by_id[src]
        tgt_node = by_id[tgt]
        if _is_phrase_node(tgt_node) and _is_concept_node(src_node):
            in_map[tgt].append(src)
        elif _is_phrase_node(src_node) and _is_concept_node(tgt_node):
            out_map[src].append(tgt)
        elif _is_concept_node(src_node) and _is_concept_node(tgt_node):
            direct_links.append(
                {
                    "connection_id": str(conn.get("id") or ""),
                    "source_id": src,
                    "source": str(src_node.get("text") or ""),
                    "linking_phrase": str(conn.get("label") or ""),
                    "target_id": tgt,
                    "target": str(tgt_node.get("text") or ""),
                }
            )

    props: list[dict[str, Any]] = []
    for node in nodes:
        if not _is_phrase_node(node):
            continue
        pid = str(node.get("id") or "")
        srcs = in_map.get(pid, [])
        tgts = out_map.get(pid, [])
        props.append(
            {
                "phrase_id": pid,
                "phrase": str(node.get("text") or ""),
                "sources": [{"id": s, "label": str(by_id[s].get("text") or "")} for s in srcs if s in by_id],
                "targets": [{"id": t, "label": str(by_id[t].get("text") or "")} for t in tgts if t in by_id],
            }
        )
    props.extend(direct_links)
    return props


def serialize_canvas_for_chat_edit(
    spec: dict[str, Any],
    *,
    selected_node_ids: list[str] | None = None,
    selected_connection_id: str | None = None,
) -> dict[str, Any]:
    """Serialize live concept-map canvas into a concise LLM-friendly snapshot."""
    nodes = [n for n in _as_list(spec.get("nodes")) if isinstance(n, dict)]
    conns = [c for c in _as_list(spec.get("connections")) if isinstance(c, dict)]

    focus_question = _strip_focus_prefix(str(spec.get("focus_question") or spec.get("topic") or ""))
    concepts: list[dict[str, Any]] = []
    root_label = ""
    by_id: dict[str, dict[str, Any]] = {}

    for node in nodes:
        nid = str(node.get("id") or "").strip()
        if not nid:
            continue
        by_id[nid] = node
        if _is_focus_node(node):
            if not focus_question:
                focus_question = _strip_focus_prefix(str(node.get("text") or ""))
            continue
        if _is_concept_node(node):
            data = _as_dict(node.get("data"))
            role = str(data.get("novakRole") or "concept")
            label = str(node.get("text") or "").strip()
            if role == "root" and not root_label:
                root_label = label
            concepts.append(
                {
                    "id": nid,
                    "label": label,
                    "role": role,
                    "level": data.get("level"),
                }
            )

    selected_info: list[dict[str, str]] = []
    for sid in selected_node_ids or []:
        node = by_id.get(str(sid))
        if node is not None:
            selected_info.append(
                {
                    "id": str(sid),
                    "type": "linking_phrase" if _is_phrase_node(node) else "concept",
                    "label": str(node.get("text") or ""),
                }
            )

    selected_conn_info: dict[str, Any] | None = None
    if selected_connection_id:
        for conn in conns:
            if str(conn.get("id") or "") == selected_connection_id:
                selected_conn_info = {
                    "id": selected_connection_id,
                    "source": str(conn.get("source") or ""),
                    "target": str(conn.get("target") or ""),
                    "label": str(conn.get("label") or ""),
                }
                break

    return {
        "focus_question": focus_question,
        "root_concept": root_label or (concepts[0]["label"] if concepts else ""),
        "concepts": concepts,
        "propositions": _extract_propositions(nodes, conns),
        "selected_nodes": selected_info,
        "selected_connection": selected_conn_info,
    }


def build_novak_chat_edit_prompt(
    instruction: str,
    snapshot: dict[str, Any],
    *,
    history: list[dict[str, str]] | None = None,
    language: str = "zh",
) -> str:
    """Build bilingual system+user planning prompt for Novak conversational edits."""
    is_zh = is_zh_language(language)
    snapshot_json = json.dumps(snapshot, ensure_ascii=False, indent=2)
    recent_turns = [
        {"role": str(item.get("role") or ""), "content": str(item.get("content") or "")[:240]}
        for item in (history or [])[-6:]
        if isinstance(item, dict) and str(item.get("content") or "").strip()
    ]
    history_json = json.dumps(recent_turns, ensure_ascii=False)

    if is_zh:
        return (
            "你是诺瓦克（Novak）分层概念图对话式编辑助手。你的任务是根据用户的自然语言要求，"
            "对当前概念图规划精确、最小化的增量修改操作，并严格返回合法 JSON 对象。\n\n"
            "【诺瓦克概念图结构规范】\n"
            "1. 每个概念节点都是简练名词短语（通常 2~8 个汉字，禁止写整句）。\n"
            "2. 每条命题严格遵循：源概念 —(无箭头)— 连接词 —(箭头)→ 目标概念。\n"
            "3. 连接词必须是精炼动词/关系短语（2~6 个汉字，如「决定于」「驱动」「受控于」「导致」「转化为」「提供……给」），绝不可为空。\n\n"
            "【支持的操作类型（operations 数组元素）】\n"
            "1. 添加概念节点：\n"
            '   {"op": "add_concept", "label": "新概念", "anchor_node": "已有概念ID或名称(可选)", '
            '"direction": "from_anchor|to_anchor|standalone", "linking_phrase": "连接词(连线时必填)", '
            '"node_type": "concept|example"}\n'
            "2. 删除概念节点（会自动清理相关连线和孤立连接词）：\n"
            '   {"op": "delete_node", "target": "概念ID或名称"}\n'
            "3. 添加连线与连接词（可引用已有节点或本轮前面刚 add_concept 创建的节点）：\n"
            '   {"op": "add_link", "source": "源概念ID或名称", "target": "目标概念ID或名称", '
            '"linking_phrase": "精炼动态连接词", "is_cross_link": false}\n'
            "4. 删除连线（断开两概念间连接，若连接词独享则一并删除连接词）：\n"
            '   {"op": "delete_link", "source": "源概念ID或名称", "target": "目标概念ID或名称", '
            '"linking_phrase": "可选连接词ID或名称", "connection_id": "可选连线ID"}\n'
            "5. 删除连接词节点（删除指定连接词及其连接的边）：\n"
            '   {"op": "delete_linking_phrase", "target": "连接词ID或名称"}\n'
            "6. 修改概念节点文字：\n"
            '   {"op": "update_node", "target": "概念ID或名称", "new_label": "新概念名"}\n'
            "7. 修改连接词文字：\n"
            '   {"op": "update_linking_phrase", "target": "连接词ID或名称(可空)", '
            '"source": "可选源概念", "target_concept": "可选目标概念", "new_label": "新连接词"}\n'
            "8. 修改焦点问题：\n"
            '   {"op": "update_focus_question", "new_focus_question": "新的焦点问题"}\n'
            "9. 在某个节点附近拓展部分内容（★当用户要求在某节点附近拓展/扩展/延伸/展开内容时必须使用此操作★）：\n"
            '   {"op": "expand_around_node", "anchor": "目标概念ID或名称", '
            '"concepts": [{"label": "新概念1", "node_type": "concept"}, '
            '{"label": "新概念2", "node_type": "concept"}, '
            '{"label": "新概念3", "node_type": "concept"}], '
            '"outward_links": ['
            '{"target": "新概念1", "linking_phrase": "连接词A"}, '
            '{"target": "新概念2", "linking_phrase": "连接词B"}, '
            '{"target": "新概念3", "linking_phrase": "连接词C"}], '
            '"inter_links": ['
            '{"source": "新概念1", "target": "新概念2", "linking_phrase": "关联词1"}, '
            '{"source": "新概念2", "target": "新概念3", "linking_phrase": "关联词2"}]}\n'
            "   ★ expand_around_node 强约束：\n"
            "   - concepts 必须且只能包含 **3 个**全新的概念，不得与画布已有概念重名；\n"
            "   - 3 个概念必须紧扣整幅图的焦点问题（focus_question）与核心主题（root_concept），同时围绕 anchor 展开；\n"
            "   - outward_links 必须由 anchor 向外连接到全部 3 个新概念（若 3 条连接词含义一致，可使用相同连接词以便折叠共享）；\n"
            "   - inter_links 必须至少包含 **2 条**这 3 个新概念之间的有向关联（如 1→2 且 2→3，或 1→2、2→3、1→3），使 3 个新节点彼此有机互连！\n\n"
            "【重要规则】\n"
            "- 优先使用画布快照中的精确节点 id；若用户说「这个节点 / 当前节点 / 它」，优先绑定 selected_nodes[0] 或最近对话上下文。\n"
            "- 若用户一句话包含多项修改（如既删节点又加连线），按顺序放入 operations 数组一次完成。\n"
            "- 若用户未指明具体操作对象且画布未选中节点，将 operations 设为 []，在 reply 中友好提示，"
            "并在 clarify_choices 给出 2~4 个可选的完整指令字符串（如「在「太阳光照量」附近拓展内容」）。\n"
            "- 只输出一个合法 JSON 对象，格式：\n"
            '{"reply": "简洁友好的中文回复，说明完成了哪些修改", "operations": [...], "clarify_choices": []}\n\n'
            f"【当前概念图状态】\n{snapshot_json}\n\n"
            f"【最近对话记录】\n{history_json}\n\n"
            f"【用户本次指令】\n{instruction.strip()}"
        )

    return (
        "You are a conversational editing assistant for Novak hierarchical concept maps. "
        "Plan precise, minimal incremental edits to the current concept map and return ONLY valid JSON.\n\n"
        "NOVAK RULES:\n"
        "1. Concepts are concise noun phrases (1-4 words; never full sentences).\n"
        "2. Every proposition follows: source_concept —(no arrow)— linking_phrase —(arrow)→ target_concept.\n"
        "3. Linking phrases must be concise active verbs/prepositions (never empty).\n\n"
        "SUPPORTED OPERATIONS (`operations` array items):\n"
        '1. {"op":"add_concept","label":"...","anchor_node":"id or label (optional)",'
        '"direction":"from_anchor|to_anchor|standalone","linking_phrase":"...","node_type":"concept|example"}\n'
        '2. {"op":"delete_node","target":"concept id or label"}\n'
        '3. {"op":"add_link","source":"concept id or label","target":"concept id or label",'
        '"linking_phrase":"...","is_cross_link":false}\n'
        '4. {"op":"delete_link","source":"...","target":"...","linking_phrase":"optional","connection_id":"optional"}\n'
        '5. {"op":"delete_linking_phrase","target":"phrase id or label"}\n'
        '6. {"op":"update_node","target":"concept id or label","new_label":"..."}\n'
        '7. {"op":"update_linking_phrase","target":"phrase id or label","source":"optional",'
        '"target_concept":"optional","new_label":"..."}\n'
        '8. {"op":"update_focus_question","new_focus_question":"..."}\n'
        '9. {"op":"expand_around_node","anchor":"concept id or label",'
        '"concepts":[{"label":"C1","node_type":"concept"},'
        '{"label":"C2","node_type":"concept"},{"label":"C3","node_type":"concept"}],'
        '"outward_links":[{"target":"C1","linking_phrase":"..."},'
        '{"target":"C2","linking_phrase":"..."},{"target":"C3","linking_phrase":"..."}],'
        '"inter_links":[{"source":"C1","target":"C2","linking_phrase":"..."},'
        '{"source":"C2","target":"C3","linking_phrase":"..."}]}\n'
        "STRICT RULES FOR expand_around_node:\n"
        "- `concepts` MUST contain EXACTLY 3 brand-new non-duplicate concepts tightly aligned with "
        "the map's focus_question and root_concept.\n"
        "- `outward_links` MUST connect `anchor` outward to all 3 new concepts.\n"
        "- `inter_links` MUST include at least 2 directed links mutually connecting the 3 new concepts.\n\n"
        "If the target is unspecified and no node is selected, return `operations: []` with a helpful reply "
        "and 2-4 clickable `clarify_choices` instruction strings.\n"
        'Return ONLY JSON: {"reply":"concise English summary","operations":[...],"clarify_choices":[]}\n\n'
        f"CURRENT CONCEPT MAP:\n{snapshot_json}\n\n"
        f"RECENT CHAT:\n{history_json}\n\n"
        f"USER INSTRUCTION:\n{instruction.strip()}"
    )


class _NovakSpecMutator:
    """Stateful deterministic patcher over a deep-copied MindGraph Canvas Persist Spec."""

    def __init__(
        self,
        spec: dict[str, Any],
        *,
        measured_dims: dict[str, dict[str, float]] | None,
        selected_node_ids: list[str] | None,
        selected_connection_id: str | None,
        language: str,
    ) -> None:
        self.spec = copy.deepcopy(spec)
        self.nodes: list[dict[str, Any]] = [n for n in _as_list(self.spec.get("nodes")) if isinstance(n, dict)]
        self.connections: list[dict[str, Any]] = [
            c for c in _as_list(self.spec.get("connections")) if isinstance(c, dict)
        ]
        self.spec["nodes"] = self.nodes
        self.spec["connections"] = self.connections
        self.spec["type"] = "concept_map"

        self.language = language
        self.selected_node_ids = [str(s) for s in (selected_node_ids or []) if str(s).strip()]
        self.selected_connection_id = (selected_connection_id or "").strip() or None
        self.existing_node_ids: set[str] = {str(n.get("id")) for n in self.nodes if n.get("id")}
        self.existing_conn_ids: set[str] = {str(c.get("id")) for c in self.connections if c.get("id")}
        self.boxes: dict[str, RectBox] = extract_existing_boxes(self.nodes, measured_dims)
        self.summary = ChatEditSummary()

    def _obstacles(self, exclude: set[str] | None = None) -> list[RectBox]:
        skip = exclude or set()
        return [box for nid, box in self.boxes.items() if nid not in skip]

    def _node_by_id(self, node_id: str) -> dict[str, Any] | None:
        for node in self.nodes:
            if str(node.get("id") or "") == node_id:
                return node
        return None

    def _resolve_node(self, ref: Any, *, kind: str = "concept") -> dict[str, Any] | None:
        """Resolve a node by exact id, exact/normalized label, substring, or active selection."""
        candidates = [
            n
            for n in self.nodes
            if (_is_phrase_node(n) if kind == "phrase" else _is_concept_node(n))
        ]
        raw = str(ref or "").strip()
        if not raw or _PRONOUN_TARGET_RE.match(raw):
            for sid in self.selected_node_ids:
                node = self._node_by_id(sid)
                if node is not None and node in candidates:
                    return node
            if not raw:
                return None

        for node in candidates:
            if str(node.get("id") or "") == raw:
                return node
        norm_ref = _norm_text(raw)
        if not norm_ref:
            return None
        for node in candidates:
            if _norm_text(str(node.get("text") or "")) == norm_ref:
                return node
        for node in candidates:
            norm_label = _norm_text(str(node.get("text") or ""))
            if norm_label and (norm_ref in norm_label or norm_label in norm_ref):
                return node
        return None

    def _make_concept_node(
        self,
        node_id: str,
        label: str,
        box: RectBox,
        *,
        node_type: str = "concept",
        level: int | None = None,
    ) -> dict[str, Any]:
        role = "example" if node_type == "example" else "concept"
        data: dict[str, Any] = {
            "novakRole": role,
            "estimatedWidth": box.width,
            "estimatedHeight": box.height,
        }
        if level is not None:
            data["level"] = level
        return {
            "id": node_id,
            "type": "branch",
            "text": label,
            "position": {"x": box.x, "y": box.y},
            "style": dict(CONCEPT_NODE_STYLE),
            "data": data,
        }

    def _make_phrase_node(
        self,
        phrase_id: str,
        label: str,
        box: RectBox,
        *,
        is_cross_link: bool = False,
    ) -> dict[str, Any]:
        return {
            "id": phrase_id,
            "type": "linking_phrase",
            "text": label,
            "position": {"x": box.x, "y": box.y},
            "data": {
                "novakRole": "linking_phrase",
                "isCrossLink": is_cross_link,
                "estimatedWidth": box.width,
                "estimatedHeight": box.height,
            },
        }

    def _append_edge(self, source: str, target: str, *, has_arrow: bool) -> str | None:
        for existing in self.connections:
            if str(existing.get("source")) == source and str(existing.get("target")) == target:
                return None
        cid = _new_id("e", self.existing_conn_ids)
        self.connections.append(
            {
                "id": cid,
                "source": source,
                "target": target,
                "arrowheadDirection": "target" if has_arrow else "none",
                "arrowheadLocked": True,
                "handlesLocked": False,
                "style": dict(UNIFIED_EDGE_STYLE),
            }
        )
        self.summary.added_connection_ids.append(cid)
        return cid

    def _remove_connections(self, predicate: Any) -> int:
        kept: list[dict[str, Any]] = []
        removed = 0
        for conn in self.connections:
            if predicate(conn):
                cid = str(conn.get("id") or "")
                if cid:
                    self.summary.deleted_connection_ids.append(cid)
                removed += 1
            else:
                kept.append(conn)
        self.connections[:] = kept
        return removed

    def _remove_node_and_edges(self, node_id: str) -> bool:
        before = len(self.nodes)
        self.nodes[:] = [n for n in self.nodes if str(n.get("id") or "") != node_id]
        if len(self.nodes) == before:
            return False
        self.boxes.pop(node_id, None)
        self.summary.deleted_node_ids.append(node_id)
        self._remove_connections(
            lambda c: str(c.get("source") or "") == node_id or str(c.get("target") or "") == node_id
        )
        return True

    def _prune_orphan_phrases(self) -> None:
        """Delete any linking_phrase that lost all incoming or all outgoing concept links."""
        while True:
            valid_concepts = {str(n.get("id") or "") for n in self.nodes if _is_concept_node(n)}
            in_deg: dict[str, int] = defaultdict(int)
            out_deg: dict[str, int] = defaultdict(int)
            for conn in self.connections:
                src = str(conn.get("source") or "")
                tgt = str(conn.get("target") or "")
                if src in valid_concepts and tgt not in valid_concepts:
                    in_deg[tgt] += 1
                elif tgt in valid_concepts and src not in valid_concepts:
                    out_deg[src] += 1
            orphans = [
                str(n.get("id") or "")
                for n in self.nodes
                if _is_phrase_node(n)
                and (in_deg.get(str(n.get("id") or ""), 0) == 0 or out_deg.get(str(n.get("id") or ""), 0) == 0)
            ]
            if not orphans:
                break
            for pid in orphans:
                self._remove_node_and_edges(pid)

    def _proposition_exists(self, src_id: str, tgt_id: str, phrase_norm: str) -> bool:
        for conn_in in self.connections:
            if str(conn_in.get("source") or "") != src_id:
                continue
            mid = str(conn_in.get("target") or "")
            mid_node = self._node_by_id(mid)
            if mid_node is None or not _is_phrase_node(mid_node):
                continue
            if phrase_norm and _norm_text(str(mid_node.get("text") or "")) != phrase_norm:
                continue
            for conn_out in self.connections:
                if str(conn_out.get("source") or "") == mid and str(conn_out.get("target") or "") == tgt_id:
                    return True
        return False

    def _default_phrase(self) -> str:
        return "关联于" if is_zh_language(self.language) else "relates to"

    def _create_bipartite_link(
        self,
        src_id: str,
        tgt_id: str,
        phrase_label: str,
        *,
        is_cross_link: bool = False,
    ) -> bool:
        if src_id == tgt_id:
            return False
        cleaned_phrase = normalize_linking_phrase(phrase_label) or self._default_phrase()
        if self._proposition_exists(src_id, tgt_id, _norm_text(cleaned_phrase)):
            return False
        src_box = self.boxes.get(src_id)
        tgt_box = self.boxes.get(tgt_id)
        if src_box is None or tgt_box is None:
            return False
        pw, ph = estimate_phrase_size(cleaned_phrase)
        pid = _new_id("lp", self.existing_node_ids)
        pbox = place_linking_phrase_between(pid, pw, ph, [src_box], [tgt_box], self._obstacles())
        self.nodes.append(self._make_phrase_node(pid, cleaned_phrase, pbox, is_cross_link=is_cross_link))
        self.boxes[pid] = pbox
        self.summary.added_node_ids.append(pid)
        self._append_edge(src_id, pid, has_arrow=False)
        self._append_edge(pid, tgt_id, has_arrow=True)
        return True

    def _op_add_concept(self, op: dict[str, Any]) -> bool:
        label = str(op.get("label") or "").strip()
        if not label:
            return False
        existing = self._resolve_node(label, kind="concept")
        if existing is not None and _norm_text(str(existing.get("text") or "")) == _norm_text(label):
            # Concept already exists; if anchor + phrase were provided, add the link instead.
            anchor = self._resolve_node(op.get("anchor_node"), kind="concept")
            direction = str(op.get("direction") or "from_anchor").strip().lower()
            phrase = str(op.get("linking_phrase") or "").strip()
            if anchor is not None and direction != "standalone":
                src, tgt = (
                    (str(existing["id"]), str(anchor["id"]))
                    if direction == "to_anchor"
                    else (str(anchor["id"]), str(existing["id"]))
                )
                return self._create_bipartite_link(src, tgt, phrase)
            return False

        anchor = self._resolve_node(op.get("anchor_node"), kind="concept")
        direction = str(op.get("direction") or ("from_anchor" if anchor else "standalone")).strip().lower()
        anchor_box = self.boxes.get(str(anchor["id"])) if anchor is not None else None
        cw, ch = estimate_concept_size(label)
        cid = _new_id("c", self.existing_node_ids)
        cbox = place_single_concept(cid, cw, ch, anchor_box, direction, self._obstacles())

        anchor_data = _as_dict(anchor.get("data")) if anchor is not None else {}
        anchor_level = anchor_data.get("level")
        new_level = (
            max(0, int(anchor_level) + (-1 if direction == "to_anchor" else 1))
            if isinstance(anchor_level, int)
            else None
        )
        node_type = str(op.get("node_type") or "concept").strip().lower()
        self.nodes.append(self._make_concept_node(cid, label, cbox, node_type=node_type, level=new_level))
        self.boxes[cid] = cbox
        self.summary.added_node_ids.append(cid)

        if anchor is not None and direction != "standalone":
            phrase = str(op.get("linking_phrase") or "").strip() or self._default_phrase()
            if direction == "to_anchor":
                self._create_bipartite_link(cid, str(anchor["id"]), phrase)
            else:
                self._create_bipartite_link(str(anchor["id"]), cid, phrase)
        return True

    def _op_delete_node(self, op: dict[str, Any]) -> bool:
        target = self._resolve_node(op.get("target"), kind="concept")
        if target is None:
            # Allow graceful fallback when user phrased a phrase deletion via delete_node.
            phrase_target = self._resolve_node(op.get("target"), kind="phrase")
            if phrase_target is not None:
                return self._remove_node_and_edges(str(phrase_target["id"]))
            return False
        removed = self._remove_node_and_edges(str(target["id"]))
        if removed:
            self._prune_orphan_phrases()
        return removed

    def _op_add_link(self, op: dict[str, Any]) -> bool:
        src = self._resolve_node(op.get("source"), kind="concept")
        tgt = self._resolve_node(op.get("target"), kind="concept")
        if src is None or tgt is None:
            return False
        phrase = str(op.get("linking_phrase") or "").strip() or self._default_phrase()
        return self._create_bipartite_link(
            str(src["id"]),
            str(tgt["id"]),
            phrase,
            is_cross_link=bool(op.get("is_cross_link", False)),
        )

    def _op_delete_linking_phrase(self, op: dict[str, Any]) -> bool:
        phrase = self._resolve_node(op.get("target"), kind="phrase")
        if phrase is None:
            return False
        return self._remove_node_and_edges(str(phrase["id"]))

    def _op_delete_link(self, op: dict[str, Any]) -> bool:
        conn_id = str(op.get("connection_id") or "").strip() or (
            self.selected_connection_id if not op.get("source") and not op.get("target") else None
        )
        if conn_id:
            target_conn = next((c for c in self.connections if str(c.get("id") or "") == conn_id), None)
            if target_conn is not None:
                removed = self._remove_connections(lambda c: str(c.get("id") or "") == conn_id)
                if removed:
                    self._prune_orphan_phrases()
                    return True

        src = self._resolve_node(op.get("source"), kind="concept")
        tgt = self._resolve_node(op.get("target"), kind="concept")
        phrase_ref = str(op.get("linking_phrase") or "").strip()
        if src is None and tgt is None and phrase_ref:
            return self._op_delete_linking_phrase({"target": phrase_ref})
        if src is None or tgt is None:
            return False

        src_id = str(src["id"])
        tgt_id = str(tgt["id"])
        mutated = False

        # 1. Remove direct concept->concept edge if present (manually drawn).
        if self._remove_connections(
            lambda c: (
                (str(c.get("source")) == src_id and str(c.get("target")) == tgt_id)
                or (str(c.get("source")) == tgt_id and str(c.get("target")) == src_id)
            )
        ):
            mutated = True

        # 2. Remove matching bipartite proposition(s) via linking_phrase node.
        phrase_norm = _norm_text(phrase_ref) if phrase_ref else ""
        matched_phrases: list[tuple[str, str, str]] = []
        for node in list(self.nodes):
            if not _is_phrase_node(node):
                continue
            pid = str(node.get("id") or "")
            if phrase_norm and _norm_text(str(node.get("text") or "")) != phrase_norm and pid != phrase_ref:
                continue
            in_srcs = {str(c.get("source")) for c in self.connections if str(c.get("target")) == pid}
            out_tgts = {str(c.get("target")) for c in self.connections if str(c.get("source")) == pid}
            if src_id in in_srcs and tgt_id in out_tgts:
                matched_phrases.append((pid, src_id, tgt_id))
            elif tgt_id in in_srcs and src_id in out_tgts:
                matched_phrases.append((pid, tgt_id, src_id))

        for pid, eff_src, eff_tgt in matched_phrases:
            in_srcs = {str(c.get("source")) for c in self.connections if str(c.get("target")) == pid}
            out_tgts = {str(c.get("target")) for c in self.connections if str(c.get("source")) == pid}
            if len(in_srcs) <= 1 and len(out_tgts) <= 1:
                self._remove_node_and_edges(pid)
            elif len(in_srcs) <= 1:
                self._remove_connections(
                    lambda c, p=pid, t=eff_tgt: str(c.get("source")) == p and str(c.get("target")) == t
                )
            else:
                self._remove_connections(
                    lambda c, s=eff_src, p=pid: str(c.get("source")) == s and str(c.get("target")) == p
                )
            mutated = True

        if mutated:
            self._prune_orphan_phrases()
        return mutated

    def _op_update_node(self, op: dict[str, Any]) -> bool:
        target = self._resolve_node(op.get("target"), kind="concept")
        new_label = str(op.get("new_label") or "").strip()
        if target is None or not new_label:
            return False
        target["text"] = new_label
        data = _as_dict(target.get("data"))
        is_root = data.get("novakRole") == "root"
        nw, nh = estimate_concept_size(new_label, is_root=is_root)
        data["estimatedWidth"] = nw
        data["estimatedHeight"] = nh
        target["data"] = data
        tid = str(target["id"])
        if tid in self.boxes:
            self.boxes[tid].width = nw
            self.boxes[tid].height = nh
        self.summary.updated_node_ids.append(tid)
        return True

    def _op_update_linking_phrase(self, op: dict[str, Any]) -> bool:
        new_label = normalize_linking_phrase(str(op.get("new_label") or ""))
        if not new_label:
            return False
        phrase = self._resolve_node(op.get("target"), kind="phrase")
        if phrase is None and op.get("source") and op.get("target_concept"):
            src = self._resolve_node(op.get("source"), kind="concept")
            tgt = self._resolve_node(op.get("target_concept"), kind="concept")
            if src is not None and tgt is not None:
                sid, tid = str(src["id"]), str(tgt["id"])
                for node in self.nodes:
                    if not _is_phrase_node(node):
                        continue
                    pid = str(node.get("id") or "")
                    has_in = any(
                        str(c.get("source")) == sid and str(c.get("target")) == pid
                        for c in self.connections
                    )
                    has_out = any(
                        str(c.get("source")) == pid and str(c.get("target")) == tid
                        for c in self.connections
                    )
                    if has_in and has_out:
                        phrase = node
                        break
        if phrase is None:
            return False
        phrase["text"] = new_label
        pw, ph = estimate_phrase_size(new_label)
        data = _as_dict(phrase.get("data"))
        data["estimatedWidth"] = pw
        data["estimatedHeight"] = ph
        phrase["data"] = data
        pid = str(phrase["id"])
        if pid in self.boxes:
            self.boxes[pid].width = pw
            self.boxes[pid].height = ph
        self.summary.updated_node_ids.append(pid)
        return True

    def _op_update_focus_question(self, op: dict[str, Any]) -> bool:
        new_q = _strip_focus_prefix(str(op.get("new_focus_question") or ""))
        if not new_q:
            return False
        banner = _format_focus_label(new_q, self.language)
        self.spec["focus_question"] = new_q
        self.spec["topic"] = banner
        for node in self.nodes:
            if _is_focus_node(node):
                node["text"] = banner
                self.summary.updated_node_ids.append(str(node.get("id") or "focus-question"))
                return True
        return True

    def _extract_triad_concepts(
        self,
        raw_concepts: list[Any],
    ) -> list[tuple[str, str, str]]:
        existing_norms = {
            _norm_text(str(n.get("text") or "")) for n in self.nodes if _is_concept_node(n)
        }
        triad: list[tuple[str, str, str]] = []
        seen_new: set[str] = set()
        for item in raw_concepts:
            if isinstance(item, str):
                label, ntype = item.strip(), "concept"
            elif isinstance(item, dict):
                label = str(item.get("label") or "").strip()
                ntype = str(item.get("node_type") or "concept").strip().lower()
            else:
                continue
            norm = _norm_text(label)
            if not label or not norm or norm in existing_norms or norm in seen_new:
                continue
            seen_new.add(norm)
            triad.append((_new_id("c", self.existing_node_ids), label, ntype))
            if len(triad) == 3:
                break
        return triad

    def _build_outward_triad_phrases(
        self,
        raw_outward: list[Any],
        triad_concepts: list[tuple[str, str, str]],
        label_to_id: dict[str, str],
    ) -> tuple[list[tuple[str, tuple[str, ...], tuple[float, float]]], dict[str, str]]:
        outward_by_target: dict[str, str] = {}
        for item in raw_outward:
            if not isinstance(item, dict):
                continue
            tid = label_to_id.get(_norm_text(str(item.get("target") or "")))
            phrase = str(item.get("linking_phrase") or "").strip()
            if tid and phrase:
                outward_by_target[tid] = phrase
        default_out = "延伸出" if is_zh_language(self.language) else "leads to"
        phrase_groups: dict[str, tuple[str, list[str]]] = {}
        for cid, _lbl, _nt in triad_concepts:
            ptext = outward_by_target.get(cid, default_out)
            pnorm = _norm_text(ptext)
            if pnorm not in phrase_groups:
                phrase_groups[pnorm] = (ptext, [cid])
            else:
                phrase_groups[pnorm][1].append(cid)

        specs: list[tuple[str, tuple[str, ...], tuple[float, float]]] = []
        labels: dict[str, str] = {}
        for ptext, targets in phrase_groups.values():
            pid = _new_id("lp", self.existing_node_ids)
            labels[pid] = ptext
            specs.append((pid, tuple(targets), estimate_phrase_size(ptext)))
        return specs, labels

    def _build_inter_triad_phrases(
        self,
        raw_inter: list[Any],
        concept_ids: tuple[str, str, str],
        label_to_id: dict[str, str],
    ) -> tuple[list[tuple[str, str, str, tuple[float, float]]], dict[str, str]]:
        specs: list[tuple[str, str, str, tuple[float, float]]] = []
        labels: dict[str, str] = {}
        seen_pairs: set[frozenset[str]] = set()
        for item in raw_inter:
            if not isinstance(item, dict):
                continue
            sid = label_to_id.get(_norm_text(str(item.get("source") or "")))
            tid = label_to_id.get(_norm_text(str(item.get("target") or "")))
            ptext = str(item.get("linking_phrase") or "").strip() or self._default_phrase()
            if not sid or not tid or sid == tid:
                continue
            pair = frozenset({sid, tid})
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            pid = _new_id("lp", self.existing_node_ids)
            labels[pid] = ptext
            specs.append((pid, sid, tid, estimate_phrase_size(ptext)))

        c1, c2, c3 = concept_ids
        fallback_inter = "影响" if is_zh_language(self.language) else "influences"
        for src_fb, tgt_fb in ((c1, c2), (c2, c3)):
            if len(specs) >= 2:
                break
            pair = frozenset({src_fb, tgt_fb})
            if pair not in seen_pairs:
                seen_pairs.add(pair)
                pid = _new_id("lp", self.existing_node_ids)
                labels[pid] = fallback_inter
                specs.append((pid, src_fb, tgt_fb, estimate_phrase_size(fallback_inter)))
        return specs, labels

    def _op_expand_around_node(self, op: dict[str, Any]) -> bool:
        anchor = self._resolve_node(op.get("anchor"), kind="concept")
        if anchor is None:
            return False
        anchor_id = str(anchor["id"])
        anchor_box = self.boxes.get(anchor_id)
        if anchor_box is None:
            return False

        raw_concepts = _as_list(op.get("concepts"))
        triad_concepts = self._extract_triad_concepts(raw_concepts)
        if len(triad_concepts) < 3:
            self.summary.warnings.append("expand_around_node_fewer_than_3_unique_concepts")
            return False

        label_to_id = {_norm_text(label): cid for cid, label, _ in triad_concepts}
        concept_ids = (triad_concepts[0][0], triad_concepts[1][0], triad_concepts[2][0])
        outward_specs, outward_labels = self._build_outward_triad_phrases(
            _as_list(op.get("outward_links")),
            triad_concepts,
            label_to_id,
        )
        inter_specs, inter_labels = self._build_inter_triad_phrases(
            _as_list(op.get("inter_links")),
            concept_ids,
            label_to_id,
        )

        triad_spec = TriadSpec(
            anchor=anchor_box,
            concept_ids=concept_ids,
            concept_sizes={cid: estimate_concept_size(lbl) for cid, lbl, _ in triad_concepts},
            outward_phrases=outward_specs,
            inter_phrases=inter_specs,
        )
        placed = place_expanded_triad(triad_spec, self._obstacles())
        anchor_data = _as_dict(anchor.get("data"))
        base_level = anchor_data.get("level")
        child_level = int(base_level) + 1 if isinstance(base_level, int) else None

        for cid, label, ntype in triad_concepts:
            box = placed[cid]
            self.nodes.append(
                self._make_concept_node(cid, label, box, node_type=ntype, level=child_level)
            )
            self.boxes[cid] = box
            self.summary.added_node_ids.append(cid)

        for pid, targets, _size in outward_specs:
            pbox = placed[pid]
            self.nodes.append(
                self._make_phrase_node(pid, outward_labels[pid], pbox, is_cross_link=False)
            )
            self.boxes[pid] = pbox
            self.summary.added_node_ids.append(pid)
            self._append_edge(anchor_id, pid, has_arrow=False)
            for tid in targets:
                self._append_edge(pid, tid, has_arrow=True)

        for pid, sid, tid, _size in inter_specs:
            pbox = placed[pid]
            self.nodes.append(
                self._make_phrase_node(pid, inter_labels[pid], pbox, is_cross_link=True)
            )
            self.boxes[pid] = pbox
            self.summary.added_node_ids.append(pid)
            self._append_edge(sid, pid, has_arrow=False)
            self._append_edge(pid, tid, has_arrow=True)

        self.summary.expanded_anchor_id = anchor_id
        return True

    def apply_operations(self, operations: list[dict[str, Any]]) -> bool:
        """Apply ordered list of planned Novak edit operations."""
        handlers = {
            "add_concept": self._op_add_concept,
            "delete_node": self._op_delete_node,
            "add_link": self._op_add_link,
            "delete_link": self._op_delete_link,
            "delete_linking_phrase": self._op_delete_linking_phrase,
            "update_node": self._op_update_node,
            "update_linking_phrase": self._op_update_linking_phrase,
            "update_focus_question": self._op_update_focus_question,
            "expand_around_node": self._op_expand_around_node,
        }
        any_mutated = False
        for op in operations:
            if not isinstance(op, dict):
                continue
            op_name = str(op.get("op") or "").strip().lower()
            handler = handlers.get(op_name)
            if handler is None:
                continue
            if handler(op):
                any_mutated = True
                self.summary.applied_ops.append(op_name)
        return any_mutated


def apply_novak_chat_operations(
    spec: dict[str, Any],
    operations: list[dict[str, Any]],
    *,
    measured_dims: dict[str, dict[str, float]] | None = None,
    selected_node_ids: list[str] | None = None,
    selected_connection_id: str | None = None,
    language: str = "zh",
) -> tuple[dict[str, Any], ChatEditSummary, bool]:
    """Deterministically apply Novak conversational edit operations to a Canvas Persist Spec."""
    mutator = _NovakSpecMutator(
        spec,
        measured_dims=measured_dims,
        selected_node_ids=selected_node_ids,
        selected_connection_id=selected_connection_id,
        language=language,
    )
    mutated = mutator.apply_operations(operations)
    return mutator.spec, mutator.summary, mutated


def _normalize_clarify_choices(raw_choices: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_choices, list):
        return []
    choices: list[dict[str, Any]] = []
    for item in raw_choices[:4]:
        if isinstance(item, str) and item.strip():
            choices.append({"index": len(choices) + 1, "label": item.strip()})
        elif isinstance(item, dict):
            label = str(item.get("label") or "").strip()
            if label:
                choices.append({"index": len(choices) + 1, "label": label})
    return choices


def _fallback_reply(mutated: bool, summary: ChatEditSummary, language: str) -> str:
    is_zh = is_zh_language(language)
    if not mutated:
        return (
            "未能在当前概念图中找到需要修改的目标，请指明具体的概念节点或连接词名称。"
            if is_zh
            else "Could not locate a matching concept or linking phrase to edit. Please specify the target name."
        )
    if summary.expanded_anchor_id:
        return (
            "已在该节点附近向外拓展了 3 个相互关联且紧扣主题的新概念及连接词。"
            if is_zh
            else "Expanded 3 interrelated, theme-aligned concepts outward from the target node."
        )
    return "已按你的要求更新概念图。" if is_zh else "Updated the concept map as requested."


async def run_novak_chat_edit(
    *,
    instruction: str,
    spec: dict[str, Any],
    selected_node_ids: list[str] | None = None,
    selected_connection_id: str | None = None,
    measured_dims: dict[str, dict[str, float]] | None = None,
    history: list[dict[str, str]] | None = None,
    language: str = "zh",
    model: str = "qwen",
    llm_caller: LLMStageCaller | None = None,
    dispatch_kwargs: dict[str, Any] | None = None,
) -> NovakChatEditResult:
    """Plan and apply conversational Novak concept-map edits end-to-end."""
    cleaned_instruction = (instruction or "").strip()
    resolved_lang = detect_prompt_language(cleaned_instruction, fallback=language or "zh")
    if not cleaned_instruction:
        msg = "请输入要对概念图进行的修改要求。" if is_zh_language(resolved_lang) else "Please enter an edit instruction."
        return NovakChatEditResult(
            success=False,
            mutated=False,
            reply=msg,
            spec=spec,
            summary=ChatEditSummary(),
        )

    snapshot = serialize_canvas_for_chat_edit(
        spec,
        selected_node_ids=selected_node_ids,
        selected_connection_id=selected_connection_id,
    )
    prompt = build_novak_chat_edit_prompt(
        cleaned_instruction,
        snapshot,
        history=history,
        language=resolved_lang,
    )

    async def _default_caller(req: LLMStageRequest) -> str | dict[Any, Any]:
        return await dispatch_llm_chat(
            phase_emit=None,
            prompt=req.prompt,
            model=model,
            structured_json=True,
            response_format=JSON_OBJECT_RESPONSE_FORMAT,
            max_tokens=req.max_tokens,
            temperature=req.temperature,
            diagram_type="concept_map",
            request_type="novak_chat_edit",
            **(dispatch_kwargs or {}),
        )

    caller = llm_caller or _default_caller
    parsed: dict[str, Any] | None = None
    for attempt in range(2):
        stage_prompt = (
            prompt
            if attempt == 0
            else (
                prompt
                + "\n\nIMPORTANT: Return ONLY a single valid JSON object with keys "
                "reply, operations, clarify_choices."
            )
        )
        raw = await caller(
            LLMStageRequest(
                stage_name="novak_chat_edit",
                prompt=stage_prompt,
                max_tokens=1600,
                temperature=0.25 if attempt == 0 else 0.05,
            )
        )
        try:
            extracted = raw if isinstance(raw, dict) else extract_json_from_response(str(raw))
            if isinstance(extracted, dict):
                parsed = extracted
                break
        except JSON_PARSE_ERRORS as exc:
            logger.warning("Novak chat edit JSON parse retry %d: %s", attempt + 1, exc)

    if parsed is None:
        msg = (
            "抱歉，解析这次修改指令时出了点问题，请换一种说法重试。"
            if is_zh_language(resolved_lang)
            else "Could not parse the edit plan; please rephrase and try again."
        )
        return NovakChatEditResult(
            success=False,
            mutated=False,
            reply=msg,
            spec=spec,
            summary=ChatEditSummary(),
        )

    operations = [op for op in _as_list(parsed.get("operations")) if isinstance(op, dict)]
    updated_spec, summary, mutated = apply_novak_chat_operations(
        spec,
        operations,
        measured_dims=measured_dims,
        selected_node_ids=selected_node_ids,
        selected_connection_id=selected_connection_id,
        language=resolved_lang,
    )
    if (
        not mutated
        and "expand_around_node_fewer_than_3_unique_concepts" in summary.warnings
    ):
        retry_prompt = (
            prompt
            + "\n\nCORRECTION: Your previous expand_around_node produced fewer than 3 brand-new unique "
            "concept labels (some duplicated existing canvas concepts). Return EXACTLY 3 brand-new "
            "non-duplicate concepts with outward_links and at least 2 inter_links."
        )
        raw_retry = await caller(
            LLMStageRequest(
                stage_name="novak_chat_edit_retry",
                prompt=retry_prompt,
                max_tokens=1600,
                temperature=0.35,
            )
        )
        try:
            retry_parsed = (
                raw_retry if isinstance(raw_retry, dict) else extract_json_from_response(str(raw_retry))
            )
            if isinstance(retry_parsed, dict):
                retry_ops = [
                    op for op in (retry_parsed.get("operations") or []) if isinstance(op, dict)
                ]
                updated_spec, summary, mutated = apply_novak_chat_operations(
                    spec,
                    retry_ops,
                    measured_dims=measured_dims,
                    selected_node_ids=selected_node_ids,
                    selected_connection_id=selected_connection_id,
                    language=resolved_lang,
                )
                parsed = retry_parsed
                operations = retry_ops
        except JSON_PARSE_ERRORS:
            pass
    choices = _normalize_clarify_choices(parsed.get("clarify_choices"))
    raw_reply = str(parsed.get("reply") or "").strip()
    if operations and not mutated:
        reply = _fallback_reply(False, summary, resolved_lang)
    else:
        reply = raw_reply or _fallback_reply(mutated, summary, resolved_lang)

    return NovakChatEditResult(
        success=True,
        mutated=mutated,
        reply=reply,
        spec=updated_spec,
        summary=summary,
        clarify_choices=choices,
    )
