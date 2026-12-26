"""Thinking coin (思维币) default constants and feature flag.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import os
from typing import Final

THINKING_COIN_SIGNUP_GRANT_DEFAULT: Final[int] = 200
THINKING_COIN_DAILY_EARN_CAP_DEFAULT: Final[int] = 135
THINKING_COIN_COST_MINDMATE_TURN_DEFAULT: Final[int] = 6
THINKING_COIN_COST_DIAGRAM_GEN_DEFAULT: Final[int] = 15
THINKING_COIN_COST_CANVAS_ASSIST_DEFAULT: Final[int] = 4

SETTING_SIGNUP_GRANT: Final[str] = "signup_grant"
SETTING_DAILY_EARN_CAP: Final[str] = "daily_earn_cap"
SETTING_COST_MINDMATE: Final[str] = "cost_mindmate_turn"
SETTING_COST_DIAGRAM: Final[str] = "cost_diagram_gen"
SETTING_COST_CANVAS: Final[str] = "cost_canvas_assist"

LEDGER_SIGNUP_GRANT: Final[str] = "signup_grant"
LEDGER_DAILY_CHECKIN: Final[str] = "daily_checkin"
LEDGER_DAILY_EXPIRE: Final[str] = "daily_expire"
LEDGER_REFERRAL: Final[str] = "referral_reward"
LEDGER_CASE: Final[str] = "case_reward"
LEDGER_TASK: Final[str] = "task_reward"
LEDGER_SUBSCRIPTION: Final[str] = "subscription_grant"
LEDGER_ALIPAY_PURCHASE: Final[str] = "alipay_purchase"
LEDGER_COUPON_REDEEM: Final[str] = "coupon_redeem"
LEDGER_AI_SPEND: Final[str] = "ai_spend"
LEDGER_ADMIN: Final[str] = "admin_adjust"

HANDLER_AUTO_LOGIN: Final[str] = "auto_login"
HANDLER_USAGE_DAILY: Final[str] = "usage_daily"
HANDLER_CLIENT_EVENT: Final[str] = "client_event"
HANDLER_NAVIGATE: Final[str] = "navigate"
HANDLER_CUSTOM_CTA: Final[str] = "custom_cta"
HANDLER_REFERRAL: Final[str] = "copy_referral_link"

EVENT_MINDMATE_SHARE: Final[str] = "mindmate_share"
EVENT_DIAGRAM_EXPORT: Final[str] = "diagram_export"
EVENT_LEARNING_SHEET: Final[str] = "learning_sheet_enable"
EVENT_DIAGRAM_SAVE: Final[str] = "diagram_save"
EVENT_DIAGRAM_TRANSLATE: Final[str] = "diagram_translate"
EVENT_DIAGRAM_SNAPSHOT: Final[str] = "diagram_snapshot"
EVENT_WORKSHOP_JOIN: Final[str] = "workshop_join"
EVENT_DRAG_PRACTICE: Final[str] = "drag_practice"

SLUG_DAILY_MINDMATE_SHARE: Final[str] = "daily_mindmate_share"
SLUG_DAILY_DIAGRAM_EXPORT: Final[str] = "daily_diagram_export"
SLUG_DAILY_LEARNING_SHEET: Final[str] = "daily_learning_sheet"
SLUG_DAILY_DIAGRAM_SAVE: Final[str] = "daily_diagram_save"
SLUG_DAILY_DIAGRAM_TRANSLATE: Final[str] = "daily_diagram_translate"
SLUG_DAILY_DIAGRAM_SNAPSHOT: Final[str] = "daily_diagram_snapshot"
SLUG_DAILY_WORKSHOP_JOIN: Final[str] = "daily_workshop_join"
SLUG_DAILY_DRAG_PRACTICE: Final[str] = "daily_drag_practice"
SLUG_DAILY_LEARNING_SHEET_AI: Final[str] = "daily_learning_sheet_ai"

SLUG_DAILY_CHECKIN: Final[str] = "daily_checkin"
SLUG_DAILY_MINDMATE: Final[str] = "daily_mindmate"
SLUG_DAILY_DIAGRAM: Final[str] = "daily_diagram_ai"
SLUG_PUBLISH_CASE: Final[str] = "publish_case"
SLUG_REFERRAL: Final[str] = "referral_register"

# Light calls: last-30-day or proxy usage is typically under ~1.5k tokens.
CANVAS_ASSIST_REQUEST_TYPES: Final[frozenset[str]] = frozenset(
    {
        "ai_brainstorm",
        "autocomplete",
        "canvas_asr",
        "canvas_live_translate",
        "canvas_translate",
        "canvas_vision",
        "concept_map_focus_suggestions",
        "concept_map_focus_validate",
        "course_voiceover",
        "doc_summary_live_audit",
        "inline_recommendations",
        "kitty_asr",
        "kitty_tts",
        "knowledge_embed",
        "knowledge_ocr",
        "knowledge_wiki",
        "mindmap_node_image",
        "relationship_labels",
        "reply_docx_title",
        "t2i_generation",
        "thinkguide",
        "zhihui_teacher_tts",
    }
)

# Mid-size turns: typically ~2k–7k tokens per billed call.
STANDARD_REQUEST_TYPES: Final[frozenset[str]] = frozenset(
    {
        "askonce",
        "clip_lesson_analysis",
        "diagram_optimize",
        "extension_video_teaching_design",
        "interactive_page_html",
        "interactive_page_plan",
        "kitty_agent_loop",
        "kitty_agent_loop_audit",
        "kitty_agent_loop_map_gen",
        "maite_learning",
        "mind_classroom_canvas_tour",
        "mind_classroom_lesson_plan",
        "mindmap_node_explain",
        "node_action_agent",
        "one_sentence_chat",
        "showcase_ai_copy",
        "showcase_ai_diagram_copy",
        "teaching_design_export",
        "voice_command_parsing",
        "voice_command_tools",
        "voice_notes_asr",
        "voice_omni",
        "zhihui_lesson_plan",
    }
)

# Heavy jobs: image batches or long ASR, typically well above 7k tokens.
HEAVY_REQUEST_TYPES: Final[frozenset[str]] = frozenset(
    {
        "clip_lesson_asr",
        "knowledge_file_asr",
        "mind_classroom_wan_batch",
        "zhihui_wan_batch",
    }
)


def _canonical_request_type(request_type: str) -> str:
    """Map legacy stored types onto the current billing name."""
    if request_type == "node_palette":
        return "ai_brainstorm"
    return request_type


def is_canvas_assist_request(request_type: str) -> bool:
    """True when this LLM call uses the canvas-assist coin price.

    Rows saved before the rename stored ``node_palette`` for AI brainstorm.
    """
    return _canonical_request_type(request_type) in CANVAS_ASSIST_REQUEST_TYPES


def is_heavy_coin_request(request_type: str) -> bool:
    """True when this call uses the diagram / heavy-job coin price."""
    key = _canonical_request_type(request_type)
    return key == "diagram_generation" or key in HEAVY_REQUEST_TYPES


THINKING_COIN_MODE_NORMAL: Final[str] = "normal"
THINKING_COIN_MODE_BATCH_INNER: Final[str] = "batch_inner"

VOICE_OMNI_REQUEST_TYPE: Final[str] = "voice_omni"


def feature_thinking_coins_enabled() -> bool:
    """True when FEATURE_THINKING_COINS env is enabled."""
    return os.getenv("FEATURE_THINKING_COINS", "False").lower() == "true"
