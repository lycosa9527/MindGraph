"""Plain MindMate replies become readable Word files."""

from __future__ import annotations

import io

from PIL import Image
from docx import Document as open_document
from docx.document import Document as DocumentType
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import RGBColor
from docx.styles.style import ParagraphStyle

from services.mindmate.reply_markdown_docx import (
    build_markdown_docx,
    reply_docx_filename,
)
from services.mindmate.reply_markdown_inline import linearize_latex


def _document_text(markdown: str) -> str:
    payload = build_markdown_docx(markdown)
    document = open_document(io.BytesIO(payload))
    chunks = [paragraph.text for paragraph in document.paragraphs]
    chunks.extend(cell.text for table in document.tables for row in table.rows for cell in row.cells)
    return "\n".join(chunks)


def _open(markdown: str) -> DocumentType:
    return open_document(io.BytesIO(build_markdown_docx(markdown)))


def _paragraph_style_ink(document: DocumentType, name: str) -> RGBColor | None:
    style = document.styles[name]
    if not isinstance(style, ParagraphStyle):
        return None
    return style.font.color.rgb


def test_markdown_docx_headings_match_body_ink() -> None:
    """Headings stay the same near-black as the body, not Word's theme blue."""
    document = _open("# 标题\n\n正文")
    ink = RGBColor(0x1C, 0x19, 0x17)
    assert _paragraph_style_ink(document, "Heading 1") == ink
    assert _paragraph_style_ink(document, "Normal") == ink
    assert document.paragraphs[0].runs[0].font.color.rgb == ink
    assert document.paragraphs[1].runs[0].font.color.rgb == ink


def test_markdown_docx_keeps_heading_and_paragraph() -> None:
    """Headings and body text survive the round trip."""
    text = _document_text("# 研讨纪要\n\n先看**问题**，再看证据。\n- 一条")
    assert "研讨纪要" in text
    assert "问题" in text
    assert "一条" in text
    assert "**" not in text


def test_reply_docx_filename_uses_heading() -> None:
    """A specific first heading still becomes the artifact name."""
    assert reply_docx_filename("# 分数的意义\n正文", "研讨文档") == "分数的意义.docx"
    assert reply_docx_filename("   ", "研讨文档") == "研讨文档.docx"


def test_reply_docx_filename_skips_generic_section_heading() -> None:
    """教学设计 first heading is 基本信息; the lesson title is used instead."""
    source = "# 基本信息\n\n《勾股定理》教学设计\n学段年级：八年级上册\n"
    assert reply_docx_filename(source, "研讨文档") == "勾股定理教学设计.docx"


def test_reply_docx_filename_skips_numbered_section_and_generic_heading() -> None:
    """Section labels and numbered clauses are not the document title."""
    numbered = "# 一、核心教学定位：从记忆特性走向理解\n记忆不是目的。\n"
    assert reply_docx_filename(numbered, "研讨文档") == "研讨文档.docx"
    generic = "# 基本信息\n学段年级：八年级\n"
    assert reply_docx_filename(generic, "教学设计") == "教学设计.docx"


def test_reply_docx_filename_ignores_later_sections_and_citations() -> None:
    """A following heading or a mentioned lesson name does not become the file name."""
    later = "# 基本信息\n\n# 导入\n从记忆走向理解。\n"
    assert reply_docx_filename(later, "研讨文档") == "研讨文档.docx"
    cited = "# 基本信息\n\n参考《勾股定理》教学设计的写法。\n"
    assert reply_docx_filename(cited, "研讨文档") == "研讨文档.docx"


def test_empty_markdown_is_rejected() -> None:
    """A blank reply is not archived as an empty document."""
    try:
        build_markdown_docx("\n\n")
    except ValueError as exc:
        assert str(exc) == "empty_reply"
    else:
        raise AssertionError("expected empty_reply")


def test_list_items_render_bold_and_absolute_value() -> None:
    """Numbered misconceptions keep bold labels and drop math delimiters."""
    source = (
        "**一、核心迷思概念识别**\n\n"
        '1. **迷思三**："$|a| = a$是恒成立的"\n'
        "* **追问**：$|5|$ 是多少？$|-5|$ 是多少？\n"
        "### 场景一：打破绝对值迷思\n"
    )
    document = _open(source)
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    assert "**" not in text
    assert "$" not in text
    assert "###" not in text
    assert "一、核心迷思概念识别" in text
    assert "|a| = a" in text
    assert "|5|" in text
    assert "|-5|" in text
    assert "场景一：打破绝对值迷思" in text
    bold = [run.text for paragraph in document.paragraphs for run in paragraph.runs if run.bold]
    assert "迷思三" in bold
    assert "追问" in bold
    math = [run.text for paragraph in document.paragraphs for run in paragraph.runs if run.italic and "|" in run.text]
    assert "|a| = a" in math


def test_multiline_display_math_drops_delimiters() -> None:
    """A fenced formula is centered text, not raw dollar signs."""
    document = _open("$$\n|a| = a\n$$\n")
    paragraph = document.paragraphs[0]
    assert paragraph.text == "|a| = a"
    assert paragraph.alignment == WD_ALIGN_PARAGRAPH.CENTER
    assert "$$" not in paragraph.text


def test_latex_commands_become_readable_text() -> None:
    """Fractions, powers, and roots survive as plain math text."""
    assert linearize_latex(r"\frac{1}{2}") == "1/2"
    assert linearize_latex(r"x^2") == "x²"
    assert linearize_latex(r"\sqrt{x}") == "√x"
    assert linearize_latex(r"a_{1}") == "a₁"
    text = _document_text(r"面积是 $\frac{1}{2}bh$。")
    assert "1/2" in text
    assert "frac" not in text
    assert "$" not in text


def test_ordered_lists_restart_and_links_are_clickable() -> None:
    """Each numbered list keeps the author's numbers, and links become Word hyperlinks."""
    document = _open("1. 甲\n2. 乙\n\n1. 丙\n\n见 [说明](https://example.com/a)\n- [x] 已做\n")
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    assert text.count("1.") == 2
    assert "2." in text
    assert "说明" in text
    assert "https://example.com/a" not in text
    assert "](" not in text
    assert "[x]" in text
    assert "已做" in text
    urls = [link.url for paragraph in document.paragraphs for link in paragraph.hyperlinks]
    assert urls == ["https://example.com/a"]


def test_bracket_display_math_spans_lines() -> None:
    """A multi-line \\[ \\] block is one formula, not leftover brackets."""
    text = _document_text("\\[\n|a|=a\n\\]\n后文还在\n")
    assert "|a|=a" in text
    assert "后文还在" in text
    assert "[" not in text
    assert "]" not in text


def test_empty_math_block_is_rejected() -> None:
    """A delimiter pair with no formula is not archived."""
    try:
        build_markdown_docx("$$\n$$\n")
    except ValueError as exc:
        assert str(exc) == "empty_reply"
    else:
        raise AssertionError("expected empty_reply")


def test_table_quote_and_code_are_structured() -> None:
    """Tables, quotes, and fenced code are not left as raw markdown."""
    source = "> 引用一句\n\n| 概念 | 例子 |\n| --- | --- |\n| 绝对值 | $|a|$ |\n\n```\ncode_sample\n```\n"
    text = _document_text(source)
    assert "引用一句" in text
    assert "概念" in text
    assert "绝对值" in text
    assert "|a|" in text
    assert "code_sample" in text
    assert "```" not in text
    assert "| --- |" not in text


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), "navy").save(buffer, format="PNG")
    return buffer.getvalue()


def test_soft_breaks_stay_in_one_paragraph() -> None:
    """A single newline is a line break, matching the chat renderer."""
    document = _open("第一行\n第二行还在同一段")
    assert len(document.paragraphs) == 1
    assert "第一行" in document.paragraphs[0].text
    assert "第二行还在同一段" in document.paragraphs[0].text


def test_setext_heading_and_reference_link() -> None:
    """Setext titles and reference links become a heading and a visible URL."""
    source = "分数的意义\n====\n\n见 [说明][note]\n\n[note]: https://example.com/note\n"
    document = _open(source)
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    heading_style = document.paragraphs[0].style
    assert heading_style is not None
    assert heading_style.name == "Heading 1"
    assert "分数的意义" in text
    assert "说明" in text
    assert "https://example.com/note" not in text
    assert "[note]" not in text
    urls = [link.url for paragraph in document.paragraphs for link in paragraph.hyperlinks]
    assert urls == ["https://example.com/note"]


def test_bare_url_and_table_without_outer_pipes() -> None:
    """Bare links stay readable, and GFM tables do not need outer pipes."""
    source = "见 https://example.com/path\n\n概念 | 例子\n--- | ---\n绝对值 | 1\n"
    document = _open(source)
    text = _document_text(source)
    assert "https://example.com/path" in text
    assert len(document.tables) == 1
    assert "概念" in text
    assert "绝对值" in text
    assert "---" not in text


def test_markdown_image_is_embedded() -> None:
    """A loaded markdown image becomes a Word picture, not leftover markup."""
    url = "https://example.com/map.png"
    document = open_document(io.BytesIO(build_markdown_docx(f"见图\n\n![思维图]({url})\n", {url: _png_bytes()})))
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    assert len(document.inline_shapes) == 1
    assert "见图" in text
    assert "![" not in text
    assert url not in text


def test_missing_image_keeps_alt_and_url() -> None:
    """When the picture cannot be loaded, the alt text and URL stay in the file."""
    text = _document_text("![思维图](https://example.com/missing.png)")
    assert "思维图" in text
    assert "https://example.com/missing.png" in text
    assert "![" not in text


def test_image_only_reply_is_kept() -> None:
    """A reply that is only a diagram picture is still a valid Word file."""
    url = "/api/temp_images/dingtalk_deadbeef_1710000000.png"
    payload = build_markdown_docx(
        f"![mg:aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee]({url})",
        {url: _png_bytes()},
    )
    document = open_document(io.BytesIO(payload))
    assert len(document.inline_shapes) == 1


def test_hidden_comments_and_thinking_are_dropped() -> None:
    """Chat-hidden comments and thinking blocks do not appear in Word."""
    source = (
        "<thinking>先想一遍</thinking>\n"
        "<!-- leftover comment -->\n"
        "正文还在\n"
        "<!-- mg-reply-kind:teaching_instruction -->\n"
    )
    text = _document_text(source)
    assert "正文还在" in text
    assert "先想一遍" not in text
    assert "leftover comment" not in text
    assert "mg-reply-kind" not in text
    assert "<!--" not in text


def test_missing_preview_image_hides_internal_path() -> None:
    """A missing diagram preview does not dump the temp-image URL into Word."""
    url = "/api/temp_images/dingtalk_deadbeef_1710000000.png"
    text = _document_text(f"见图\n\n![mg:aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee]({url})\n")
    assert "见图" in text
    assert url not in text
    assert "mg:" not in text
    assert "![" not in text
