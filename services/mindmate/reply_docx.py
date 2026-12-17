"""Build the Word file archived from one MindMate seminar reply."""

from __future__ import annotations

import logging

from services.diagram.assistant_markdown import strip_diagram_id_html_comments
from services.infrastructure.http.error_handler import LLMServiceError
from services.llm import llm_service
from services.mindmate.reply_markdown_docx import (
    build_markdown_docx,
    normalize_title_phrase,
    stated_reply_title,
)
from services.mindmate.teaching_design_docx import build_teaching_design_docx
from services.mindmate.teaching_design_flag import (
    is_teaching_instruction_text,
    strip_reply_kind_markers,
)
from services.mindmate.teaching_design_llm import complete_teaching_design_spec
from services.mindmate.teaching_design_parse import parse_teaching_design_markdown
from services.redis.cache.redis_org_cache import org_cache
from services.utils.error_types import DATABASE_ERRORS, LLM_PIPELINE_ERRORS, REDIS_ERRORS

logger = logging.getLogger(__name__)

_MAX_MARKDOWN_CHARS = 200_000
_ORG_LOOKUP_ERRORS = (*REDIS_ERRORS, *DATABASE_ERRORS)
_TITLE_LLM_ERRORS = (*LLM_PIPELINE_ERRORS, LLMServiceError)
_FALLBACK_TITLES = {
    "plain": ("研讨文档", "研討文件", "Seminar document"),
    "teaching": ("教学设计", "教學設計", "Teaching design"),
}
_TITLE_SYSTEM = (
    "你给一份教研文档起标题。概括正文在讲什么，不超过18个字，用正文的语言。"
    "优先用课题或课名，例如「勾股定理教学设计」。"
    "不要用栏目名（基本信息、摘要、教学内容分析），不要带「一、」这类序号。"
    "只输出标题本身，不要引号、扩展名或解释。"
)


def _fallback_title(kind: str, output_language: str) -> str:
    """Filename stem when no title can be found, in the account output language."""
    simplified, traditional, english = _FALLBACK_TITLES[kind]
    code = (output_language or "").strip().lower()
    if code == "zh":
        return simplified
    if code.startswith("zh"):
        return traditional
    return english


async def _org_template_key(organization_id: int | None) -> str | None:
    if organization_id is None:
        return None
    try:
        org = await org_cache.get_by_id(int(organization_id))
    except _ORG_LOOKUP_ERRORS:
        logger.warning(
            "[ReplyDocx] org_template_lookup_failed org=%s",
            organization_id,
            exc_info=True,
        )
        return None
    if org is None:
        return None
    raw = getattr(org, "teaching_design_template_key", None)
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


async def build_archived_reply_docx(
    markdown: str,
    *,
    user_prompt: str | None,
    user_id: int | None,
    organization_id: int | None,
    teacher_name: str | None,
    output_language: str = "zh",
) -> tuple[bytes, str]:
    """Return docx bytes and a filename for a stored assistant reply."""
    source = (markdown or "").strip()
    if not source:
        raise ValueError("empty_reply")
    if len(source) > _MAX_MARKDOWN_CHARS:
        raise ValueError("reply_too_large")
    if is_teaching_instruction_text(source):
        cleaned = strip_reply_kind_markers(source)
        parsed = parse_teaching_design_markdown(cleaned)
        spec = await complete_teaching_design_spec(
            parsed,
            cleaned,
            user_id=user_id,
            organization_id=organization_id,
            teacher_name=teacher_name,
        )
        template_key = await _org_template_key(organization_id)
        payload = build_teaching_design_docx(spec, template_key=template_key)
        stem = await resolve_reply_docx_stem(
            cleaned,
            fallback=_fallback_title("teaching", output_language),
            preferred=(spec.title or "").strip(),
            hint=(user_prompt or "").strip(),
            user_id=user_id,
            organization_id=organization_id,
        )
        return payload, f"{stem}.docx"
    cleaned = strip_diagram_id_html_comments(source).strip()
    payload = build_markdown_docx(cleaned)
    stem = await resolve_reply_docx_stem(
        cleaned,
        fallback=_fallback_title("plain", output_language),
        hint=(user_prompt or "").strip(),
        user_id=user_id,
        organization_id=organization_id,
    )
    return payload, f"{stem}.docx"


async def resolve_reply_docx_stem(
    markdown: str,
    *,
    fallback: str,
    preferred: str = "",
    hint: str = "",
    user_id: int | None,
    organization_id: int | None,
) -> str:
    """Use a stated lesson title, otherwise ask for a short summary title."""
    stated = normalize_title_phrase(preferred) or stated_reply_title(markdown)
    if stated:
        return stated
    summarized = await _llm_short_title(
        markdown,
        hint=hint,
        user_id=user_id,
        organization_id=organization_id,
    )
    return summarized or fallback


def _title_user_prompt(markdown: str, hint: str) -> str:
    body = (markdown or "")[:4000]
    request = (hint or "").strip()[:200]
    if request:
        return f"用户请求：{request}\n\n正文：\n{body}"
    return f"正文：\n{body}"


async def _llm_short_title(
    markdown: str,
    *,
    hint: str,
    user_id: int | None,
    organization_id: int | None,
) -> str | None:
    """Ask the model for a short filename when the body has no lesson title."""
    try:
        raw = await llm_service.chat(
            prompt=_title_user_prompt(markdown, hint),
            system_message=_TITLE_SYSTEM,
            model="qwen",
            temperature=0.2,
            max_tokens=40,
            user_id=user_id,
            organization_id=organization_id,
            request_type="reply_docx_title",
            endpoint_path="/api/mindmate/seminar/reply-artifacts",
            use_knowledge_base=False,
        )
    except _TITLE_LLM_ERRORS:
        logger.warning("[ReplyDocx] short_title_llm_failed", exc_info=True)
        return None
    return normalize_title_phrase(raw) or None
