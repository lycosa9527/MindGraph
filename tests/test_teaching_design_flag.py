"""Tests for teaching-instruction reply markers and workflow outputs."""

from __future__ import annotations

from services.diagram.assistant_markdown import strip_diagram_id_html_comments
from services.mindmate.teaching_design_flag import (
    ensure_teaching_instruction_marker,
    is_teaching_design_document,
    is_teaching_design_reply,
    is_teaching_instruction_text,
    mindmate_meta_from_workflow_chunk,
    parse_reply_kind_from_outputs,
    parse_reply_kind_from_text,
    strip_reply_kind_markers,
    teaching_instruction_from_request,
)


def test_parse_comment_and_bracket_markers() -> None:
    """HTML comment and bracket fallback both identify teaching_instruction."""
    comment = "正文\n<!-- mg-reply-kind:teaching_instruction -->"
    bracket = "正文\n[mg-reply-kind:teaching_instruction]"
    assert parse_reply_kind_from_text(comment) == "teaching_instruction"
    assert parse_reply_kind_from_text(bracket) == "teaching_instruction"
    assert is_teaching_instruction_text(comment) is True
    assert is_teaching_instruction_text("普通问答") is False


def test_strip_hides_markers_from_display_and_dingtalk() -> None:
    """Web/DingTalk display paths must not show either marker."""
    raw = "课例正文\n<!-- mg-reply-kind:teaching_instruction -->\n[mg-reply-kind:teaching_instruction]"
    stripped = strip_reply_kind_markers(raw)
    assert "mg-reply-kind" not in stripped
    assert "课例正文" in stripped
    outbound = strip_diagram_id_html_comments(raw)
    assert "mg-reply-kind" not in outbound


def test_workflow_outputs_and_request_gate() -> None:
    """Workflow outputs and request reply_kind both authorize export."""
    assert parse_reply_kind_from_outputs({"mg_reply_kind": "teaching_instruction"})
    assert parse_reply_kind_from_outputs({"export_word_template": True})
    assert parse_reply_kind_from_outputs({"export_word_template": "true"})
    assert parse_reply_kind_from_outputs({"other": 1}) is None
    complete = (
        "## 基本信息\n课例名称：《呼吸作用》教学设计\n"
        "## 教学内容分析\n本节围绕细胞呼吸展开。\n"
        "## 学习活动设计\n环节一\n"
    )
    fragment = "### 环节一：创设情境（细化版）\n<!-- mg-reply-kind:teaching_instruction -->"
    assert is_teaching_design_document(complete) is True
    marked_complete = complete + "\n<!-- mg-reply-kind:teaching_instruction -->"
    assert is_teaching_design_reply(marked_complete) is True
    assert is_teaching_design_document(fragment) is False
    assert is_teaching_design_reply(fragment) is False
    assert teaching_instruction_from_request("teaching_instruction", complete) is True
    assert teaching_instruction_from_request("teaching_instruction", "no marker") is False
    assert teaching_instruction_from_request("teaching_instruction", fragment) is False
    assert teaching_instruction_from_request(None, "plain") is False
    meta = mindmate_meta_from_workflow_chunk(
        {"event": "workflow_finished", "data": {"outputs": {"mg_reply_kind": "teaching_instruction"}}}
    )
    assert meta is not None
    assert meta["event"] == "mindmate_meta"
    assert mindmate_meta_from_workflow_chunk({"event": "node_finished"}) is None


def test_ensure_marker_is_idempotent() -> None:
    """Workflow-only flags still leave a marker the seminar button can read."""
    stamped = ensure_teaching_instruction_marker("课例正文")
    assert is_teaching_instruction_text(stamped) is True
    assert ensure_teaching_instruction_marker(stamped) == stamped
    assert ensure_teaching_instruction_marker("  ") == "  "
