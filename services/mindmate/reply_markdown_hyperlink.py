"""Clickable Word hyperlinks for MindMate markdown replies."""

from __future__ import annotations

from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import RGBColor
from docx.text.paragraph import Paragraph

from services.mindmate.reply_markdown_inline import InlineSpan, clean_docx_text

_LINK_BLUE = RGBColor(0x05, 0x63, 0xC1)
_CODE_FONT = "Consolas"
_MATH_FONT = "Cambria Math"


def add_markdown_hyperlink(paragraph: Paragraph, span: InlineSpan) -> None:
    """Write one markdown link as a Word hyperlink."""
    url = (span.link or "").strip()
    text = clean_docx_text(span.text or url)
    if not url or not text:
        return
    run = paragraph.add_run(text)
    run.bold = span.bold
    run.italic = span.italic or span.math
    run.font.strike = span.strike
    run.underline = True
    run.font.color.rgb = _LINK_BLUE
    if span.code:
        run.font.name = _CODE_FONT
    elif span.math:
        run.font.name = _MATH_FONT
    rel_id = paragraph.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), rel_id)
    run_element = run.element
    parent = run_element.getparent()
    if parent is None:
        return
    parent.replace(run_element, hyperlink)
    hyperlink.append(run_element)
