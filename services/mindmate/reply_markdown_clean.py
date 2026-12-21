"""Visible MindMate reply markdown for Word export."""

from __future__ import annotations

import re

from services.diagram.assistant_markdown import strip_diagram_id_html_comments
from services.mindbot.core.reply_thinking import split_tag_embedded_reasoning

_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)


def visible_reply_markdown(markdown: str) -> str:
    """Drop thinking blocks and HTML comments that the chat renderer hides."""
    visible = split_tag_embedded_reasoning(markdown or "").answer
    without_markers = strip_diagram_id_html_comments(visible)
    return _HTML_COMMENT_RE.sub("", without_markers).strip()
