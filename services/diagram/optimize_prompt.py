"""
Constrained-optimizer prompts for one-click diagram optimize.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
from typing import Any, Dict

from models.requests.requests_diagram_optimize import OptimizeDiagramConstraints
from services.diagram.optimize_source import (
    alias_source_tree,
    build_optimize_source_tree,
    index_source_tree,
)
from services.diagram.semantic_spec_validation import normalize_diagram_type_slug
from utils.prompt_locale import output_language_instruction

_SPEC_SHAPES = {
    "mind_map": (
        '{"topic":"...","topic_source_ids":["topic"],"children":[{"text":"...","source_ids":["id"],"children":[]}]}'
    ),
    "tree_map": (
        '{"topic":"...","topic_source_ids":["topic"],"dimension":"...",'
        '"children":[{"text":"...","source_ids":["id"],"children":[]}],'
        '"alternative_dimensions":[]}'
    ),
    "bubble_map": '{"topic":"...","topic_source_ids":["topic"],"attributes":["..."]}',
    "circle_map": '{"topic":"...","topic_source_ids":["topic"],"context":["..."]}',
    "double_bubble_map": (
        '{"left":"...","right":"...","similarities":["..."],"left_differences":["..."],"right_differences":["..."]}'
    ),
    "brace_map": (
        '{"whole":"...","dimension":"...","parts":[{"name":"...","subparts":[{"name":"..."}]}],'
        '"alternative_dimensions":[]}'
    ),
    "flow_map": '{"title":"...","steps":["..."],"substeps":[{"step":"...","substeps":["..."]}]}',
    "multi_flow_map": '{"event":"...","causes":["..."],"effects":["..."]}',
    "bridge_map": (
        '{"relating_factor":"...","dimension":"...",'
        '"analogies":[{"left":"...","right":"...","id":0}],"alternative_dimensions":[]}'
    ),
    "concept_map": (
        '{"topic":"...","topic_source_ids":["topic"],"children":[{"text":"...","source_ids":["n0"],"children":[]}]}'
    ),
}


def _json_for_prompt(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _lock_lines(policy: str, constraints: OptimizeDiagramConstraints) -> str:
    lock_theme = policy == "structure" or constraints.lock_theme
    lock_framework = policy == "structure" or constraints.lock_framework
    lock_nodes = policy == "structure" or constraints.keep_existing_nodes
    lock_knowledge = policy == "structure" or constraints.lock_knowledge
    lines = []
    if lock_theme:
        lines.append("锁定主题范围：根主题和一级主题不得新增，主题词不得替换。")
    else:
        lines.append("未锁定主题范围：仍不得换成原图没有的题目，但一级主题可按原节点归并或调序。")
    if lock_framework:
        lines.append("锁定原框架：层级深度、主干分支数量不变，只允许调序或合并子节点。")
    else:
        lines.append("未锁定原框架：可以把原有节点调到更合适的原有层级，但不得新增主干主题。")
    if lock_nodes:
        lines.append("锁定原节点：不得增删节点，只允许改写表达。")
    else:
        lines.append("未锁定原节点：允许合并或删除原节点；合并时 source_ids 写入全部来源，删除写入 removed。")
    if lock_knowledge:
        lines.append("锁定知识点：不得新增原图没有的知识点、事实、数据、例子。")
    return "\n".join(f"- {line}" for line in lines)


def build_optimize_prompts(
    *,
    spec: Dict[str, Any],
    diagram_type: str,
    policy: str,
    constraints: OptimizeDiagramConstraints,
    language: str,
) -> tuple[str, str]:
    """Return (system, user) prompts for one constrained optimize call."""
    slug = normalize_diagram_type_slug(diagram_type)
    tree = build_optimize_source_tree(spec, slug)
    tree, _aliases = alias_source_tree(tree)
    indexed = index_source_tree(tree)
    texts = [item["text"] for item in indexed.values() if item["text"]]
    max_chars = max((len(text) for text in texts), default=24)
    total_chars = sum(len(text) for text in texts)
    shape = _SPEC_SHAPES.get(slug, '{"topic":"...","topic_source_ids":["topic"]}')
    if policy == "structure":
        mode_rules = (
            "当前模式：reorder_only。\n"
            "- 只允许同层调序和分组。\n"
            "- 不得改写文字、增删节点、合并节点。\n"
            "- 每个输出节点的 source_ids 只能有一个原图 id，文字必须与该原节点完全一致。"
        )
    else:
        mode_rules = (
            "当前模式：content_optimize。\n"
            "- 只允许去重、合并、压缩、调序、统一术语、改写长句。\n"
            "- 不得新增内容。改写只能缩短或理顺原句，不能写成原图没有的新意思。"
        )
    system_message = (
        "你是“思维导图受约束优化器”，不是内容生成器。\n"
        "唯一事实源是用户提供的原图结构化数据（JSON）。"
        "禁止自由发挥，禁止新增原图没有的主题、知识点、事实、数据、例子。\n"
        "必须遵守：\n"
        "1. 原图每个节点都有 id。输出节点必须带 source_ids，且 source_ids 必须指向原图节点。\n"
        "2. 默认禁止新增节点。合并节点时 source_ids 可包含多个原节点；删除节点写入 removed。\n"
        "3. 锁定主题范围时：根主题和一级主题不得新增，主题词不得替换。\n"
        "4. 锁定原框架时：层级深度、主干分支数量不变，只允许调序或合并子节点。\n"
        "5. 锁定原节点时：不得增删节点，只允许改写表达。\n"
        "6. 锁定知识点时：不得新增原图没有的知识点、事实、数据、例子。\n"
        "7. reorder_only 模式：只允许同层调序和分组，不得改写文字、增删节点、合并节点。\n"
        "8. content_optimize 模式：只允许去重、合并、压缩、调序、统一术语、改写长句；不得新增内容。\n"
        "9. 字数约束：每节点不超过 max_chars_per_node；总字数不超过原图 total_ratio。\n"
        "10. 信息不足时输出 warning，不得补全。\n"
        "11. 输出必须包含：optimized_map、diff、compliance_check、warnings、change_reasons。\n"
        f"{mode_rules}\n"
        "本次锁定：\n"
        f"{_lock_lines(policy, constraints)}\n"
        "硬性输出：\n"
        "- 保持原图示类型，不要改成另一种图。\n"
        "- 只输出一个紧凑 JSON 对象，不要 Markdown，不要解释。\n"
        "- diff、warnings、change_reasons 只写必要条目，不要复述整张图。\n"
        f"- optimized_map 的形状必须是：{shape}\n"
        "- 根节点用 topic_source_ids，其余节点用 source_ids。\n"
        f"{output_language_instruction(language)}"
    )
    user_message = (
        f"图示类型：{slug}\n"
        f"max_chars_per_node：{max_chars}\n"
        "total_ratio：1.0\n"
        f"原图总字数：{total_chars}\n"
        f"原图结构化数据：\n{_json_for_prompt(tree)}\n"
        "请输出包含 optimized_map、diff、compliance_check、warnings、change_reasons 的 JSON。"
        "若有删除，同时给出 removed。"
    )
    return system_message, user_message
