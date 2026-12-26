"""
Common Pydantic Models and Enums
=================================

Shared models and enumerations used across requests and responses.

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from enum import Enum


class DiagramType(str, Enum):
    """Supported diagram types"""

    BUBBLE_MAP = "bubble_map"
    BRIDGE_MAP = "bridge_map"
    TREE_MAP = "tree_map"
    CIRCLE_MAP = "circle_map"
    DOUBLE_BUBBLE_MAP = "double_bubble_map"
    MULTI_FLOW_MAP = "multi_flow_map"
    FLOW_MAP = "flow_map"
    BRACE_MAP = "brace_map"
    CONCEPT_MAP = "concept_map"
    MIND_MAP = "mind_map"


class LLMModel(str, Enum):
    """Supported LLM models"""

    QWEN = "qwen"
    DEEPSEEK = "deepseek"
    EXPRESS = "express"
    KIMI = "kimi"
    GLM = "glm"
    DOUBAO = "doubao"
    QWEN36_FLASH = "qwen3.6-flash"
    QWEN37_PLUS = "qwen3.7-plus"
    QWEN38_FLASH = "qwen3.8-flash"
    QWEN3_MAX = "qwen3-max"
    DOUBAO21 = "doubao21"


# Canvas picker plus older diagram keys. Palette stays on its own whitelist.
CANVAS_LLM_MODEL_KEYS = frozenset(
    {
        LLMModel.EXPRESS.value,
        LLMModel.QWEN.value,
        LLMModel.DEEPSEEK.value,
        LLMModel.DOUBAO.value,
        LLMModel.KIMI.value,
        LLMModel.GLM.value,
        LLMModel.QWEN38_FLASH.value,
        LLMModel.QWEN3_MAX.value,
        LLMModel.DOUBAO21.value,
    }
)


def canonical_canvas_llm_model(value: str) -> str:
    """Saved diagrams and older clients still name the GLM Flash slot ``kimi``."""
    if value == LLMModel.KIMI.value:
        return LLMModel.GLM.value
    return value


class Language(str, Enum):
    """Supported languages"""

    ZH = "zh"
    EN = "en"
    AZ = "az"
