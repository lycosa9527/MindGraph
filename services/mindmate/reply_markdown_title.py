"""Filename stems taken from a MindMate reply's opening markdown."""

from __future__ import annotations

import re

from services.mindmate.reply_markdown_inline import inline_plain_text

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_BOLD_TITLE_RE = re.compile(r"^\*\*(.+)\*\*$")
_SAFE_NAME = re.compile(r"[^\w\-.\u4e00-\u9fff]+", re.UNICODE)
_TITLE_BOOK_LINE_RE = re.compile(r"^[《“\"]([^》”\"]{1,40})[》”\"]\s*教学设计")
_LESSON_NAME_RE = re.compile(r"^(?:课例名称|课题名称|课程名称|课题|课名|题目|标题)\s*[：:]\s*(.+)$")
_LABEL_PREFIX_RE = re.compile(r"^(?:标题|题目|课题名称|课例名称|课程名称|课题|课名)\s*[：:]\s*")
_OUTLINE_PREFIX_RE = re.compile(
    r"^(?:(?:[0-9]{1,2}|[一二三四五六七八九十]+)\s*[、.．)）]|[（(][0-9一二三四五六七八九十]+[)）])"
)
_CLAUSE_PUNCT_RE = re.compile(r"[。！？；：:，,]")
_EDGE_PUNCT = "。！？；：:，,.!?;、\"'“”「」"
_TITLE_MAX_CHARS = 18
_OPENING_LINES = 16
_GENERIC_DOCX_STEMS = frozenset(
    {
        "基本信息",
        "摘要",
        "总结",
        "教学内容分析",
        "学习者分析",
        "学习目标及重难点",
        "学习目标",
        "思维训练点",
        "学习活动设计",
        "课例结构",
        "板书设计",
        "作业与拓展学习设计",
        "作业与拓展",
        "素材设计",
        "研讨文档",
        "教学设计",
        "导入",
        "新授",
        "练习",
        "小结",
        "反思",
        "教学过程",
        "教学反思",
        "学情分析",
        "教材分析",
        "教学目标",
        "教学重难点",
        "设计意图",
        "附录",
    }
)


def sanitize_docx_stem(name: str, fallback: str) -> str:
    """Keep a short filename stem that is safe on disk and in headers."""
    cleaned = _SAFE_NAME.sub("-", (name or "").strip())[:80].strip("-.")
    return cleaned or fallback


def reply_docx_filename(markdown: str, fallback: str) -> str:
    """Name the file from a stated lesson title, or the caller fallback."""
    return f"{stated_reply_title(markdown) or fallback}.docx"


def normalize_title_phrase(text: str) -> str:
    """One line into a filename stem. Section labels and sentences return empty."""
    raw = (text or "").strip()
    if not raw:
        return ""
    line = _LABEL_PREFIX_RE.sub("", raw.splitlines()[0].strip().strip("\"'“”"), count=1).strip()
    return _book_title_stem(line) or _title_phrase_stem(line)


def stated_reply_title(markdown: str) -> str:
    """Lesson title written at the top. Later section headings are not titles."""
    opening = [line.strip() for line in (markdown or "").splitlines() if line.strip()]
    opening = opening[:_OPENING_LINES]
    for line in opening:
        stem = _book_title_stem(line) or _lesson_field_stem(line)
        if stem:
            return stem
    for line in opening:
        phrase = _section_phrase(line)
        if phrase is None:
            continue
        return _book_title_stem(phrase) or _title_phrase_stem(phrase)
    return ""


def _book_title_stem(line: str) -> str:
    match = _TITLE_BOOK_LINE_RE.match(line.strip())
    if match is None:
        return ""
    stem = sanitize_docx_stem(f"{match.group(1).strip()}教学设计", "")
    if not stem or stem in _GENERIC_DOCX_STEMS:
        return ""
    return stem


def _lesson_field_stem(line: str) -> str:
    match = _LESSON_NAME_RE.match(line.strip())
    if match is None:
        return ""
    return normalize_title_phrase(match.group(1))


def _section_phrase(line: str) -> str | None:
    heading = _HEADING_RE.match(line.strip())
    if heading:
        return heading.group(2)
    return _bold_title(line)


def _bold_title(line: str) -> str | None:
    match = _BOLD_TITLE_RE.fullmatch(line.strip())
    if match is None:
        return None
    inner = match.group(1).strip()
    if not inner or "**" in inner or len(inner) > 80:
        return None
    return inner


def _title_phrase_stem(text: str) -> str:
    plain = inline_plain_text(text or "").strip().strip(_EDGE_PUNCT).lstrip("#").strip()
    if not plain or _OUTLINE_PREFIX_RE.match(plain) or _CLAUSE_PUNCT_RE.search(plain):
        return ""
    stem = sanitize_docx_stem(plain, "")
    if not stem or stem in _GENERIC_DOCX_STEMS or "-" in stem:
        return ""
    if len(stem) < 2 or len(stem) > _TITLE_MAX_CHARS:
        return ""
    return stem
