"""Turn a MindMate reply into a Word document with markdown and math rendered."""

from __future__ import annotations

import io
import re
from collections.abc import Mapping

from docx import Document as create_document
from docx.document import Document as DocumentType
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.styles.style import ParagraphStyle
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from services.mindmate.reply_markdown_clean import visible_reply_markdown
from services.mindmate.reply_markdown_hyperlink import add_markdown_hyperlink
from services.mindmate.reply_markdown_inline import (
    InlineSpan,
    clean_docx_text,
    linearize_latex,
    parse_inline,
)
from services.mindmate.reply_markdown_title import (
    normalize_title_phrase,
    reply_docx_filename,
    stated_reply_title,
)
from services.utils.error_types import FILE_IO_ERRORS

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_SETEXT_RE = re.compile(r"^(=+|-+)\s*$")
_LIST_RE = re.compile(r"^([ \t]*)([-+*]|\d{1,3}[.)])\s+(.*?)\s*$")
_HR_RE = re.compile(r"^([-*_])\1{2,}\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$")
_BOLD_TITLE_RE = re.compile(r"^\*\*(.+)\*\*$")
_REF_DEF_RE = re.compile(r"^\[([^\]]+)\]:\s+(\S+)")
_REF_USE_RE = re.compile(r"(!?)\[([^\]]*)\]\[([^\]]*)\]")
_MATH_FONT = "Cambria Math"
_CODE_FONT = "Consolas"
_ORDERED_HANG_CM = 1.0
_BULLET_HANG_CM = 0.6
_IMAGE_WIDTH_CM = 14.5
_INK = RGBColor(0x1C, 0x19, 0x17)
_INK_STYLES = (
    "Normal",
    "Heading 1",
    "Heading 2",
    "Heading 3",
    "Heading 4",
    "Heading 5",
    "Heading 6",
)

__all__ = [
    "build_markdown_docx",
    "normalize_title_phrase",
    "reply_docx_filename",
    "stated_reply_title",
]


def build_markdown_docx(markdown: str, images: Mapping[str, bytes] | None = None) -> bytes:
    """Write headings, lists, tables, images, and formulas into a new docx."""
    document = create_document()
    _apply_ink_styles(document)
    loaded = dict(images or {})
    visible = visible_reply_markdown(markdown)
    lines = _expand_reference_links(visible).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    index = 0
    while index < len(lines):
        if not lines[index].strip():
            index += 1
            continue
        next_index = _write_block(document, lines, index, loaded)
        if next_index <= index:
            index += 1
            continue
        index = next_index
    if not _document_has_text(document):
        raise ValueError("empty_reply")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _expand_reference_links(markdown: str) -> str:
    defs: dict[str, str] = {}
    kept: list[str] = []
    for line in (markdown or "").splitlines():
        match = _REF_DEF_RE.match(line.strip())
        if match:
            defs[match.group(1).strip().lower()] = match.group(2)
            continue
        kept.append(line)
    text = "\n".join(kept)

    def _replace(match: re.Match[str]) -> str:
        label = match.group(2)
        key = (match.group(3) or label).strip().lower()
        url = defs.get(key)
        if not url:
            return match.group(0)
        return f"{match.group(1)}[{label}]({url})"

    return _REF_USE_RE.sub(_replace, text)


def _write_block(
    document: DocumentType,
    lines: list[str],
    index: int,
    images: dict[str, bytes],
) -> int:
    line = lines[index]
    if _opening_fence(line):
        return _write_fence(document, lines, index)
    if _is_table(lines, index):
        return _write_table(document, lines, index, images)
    heading = _HEADING_RE.match(line.strip())
    if heading:
        _write_heading(document, len(heading.group(1)), heading.group(2).strip(), images)
        return index + 1
    setext = _setext_level(lines, index)
    if setext is not None:
        _write_heading(document, setext, line.strip(), images)
        return index + 2
    if _HR_RE.match(line.strip()):
        _write_rule(document)
        return index + 1
    if line.lstrip().startswith(">"):
        return _write_quote(document, lines, index, images)
    if _LIST_RE.match(line):
        return _write_list(document, lines, index, images)
    if _is_indented_code(line):
        return _write_indented_code(document, lines, index)
    title = _bold_title(line)
    if title is not None:
        _write_heading(document, 2, title, images)
        return index + 1
    display_end = _write_display_math(document, lines, index)
    if display_end is not None:
        return display_end
    return _write_paragraph_run(document, lines, index, images)


def _apply_ink_styles(document: DocumentType) -> None:
    """Use the chat's near-black for headings and body. Word's theme blues stay out."""
    for name in _INK_STYLES:
        style = document.styles[name]
        if not isinstance(style, ParagraphStyle):
            raise ValueError(f"{name} is not a paragraph style")
        style.font.color.rgb = _INK


def _ink(run: Run) -> None:
    run.font.color.rgb = _INK


def _write_heading(document: DocumentType, level: int, text: str, images: dict[str, bytes]) -> None:
    style = f"Heading {min(max(level, 1), 6)}"
    paragraph = document.add_paragraph(style=style)
    _write_spans(paragraph, parse_inline(text), images)


def _write_paragraph(
    document: DocumentType,
    text: str,
    images: dict[str, bytes],
    *,
    quote: bool = False,
) -> None:
    paragraph = document.add_paragraph()
    if quote:
        paragraph.paragraph_format.left_indent = Cm(0.75)
    chunks = text.split("\n")
    spans = parse_inline(chunks[0], italic=quote)
    if len(chunks) == 1 and _is_display_math(chunks[0], spans):
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _write_spans(paragraph, spans, images)
    for chunk in chunks[1:]:
        paragraph.add_run().add_break()
        _write_spans(paragraph, parse_inline(chunk, italic=quote), images)


def _write_paragraph_run(
    document: DocumentType,
    lines: list[str],
    index: int,
    images: dict[str, bytes],
) -> int:
    parts = [lines[index].rstrip()]
    index += 1
    while index < len(lines) and lines[index].strip() and not _starts_block(lines, index):
        parts.append(lines[index].rstrip())
        index += 1
    _write_paragraph(document, "\n".join(parts), images)
    return index


def _write_quote(
    document: DocumentType,
    lines: list[str],
    index: int,
    images: dict[str, bytes],
) -> int:
    parts: list[str] = []
    while index < len(lines) and lines[index].lstrip().startswith(">"):
        body = re.sub(r"^\s*>\s?", "", lines[index]).rstrip()
        if body:
            parts.append(body)
        index += 1
    if parts:
        _write_paragraph(document, "\n".join(parts), images, quote=True)
    return index


def _write_list(
    document: DocumentType,
    lines: list[str],
    index: int,
    images: dict[str, bytes],
) -> int:
    while index < len(lines):
        match = _LIST_RE.match(lines[index])
        if match is None:
            break
        indent, marker, body = match.group(1), match.group(2), match.group(3)
        index += 1
        extras: list[str] = []
        while index < len(lines) and _is_list_continuation(lines[index]):
            extras.append(lines[index].strip())
            index += 1
        _write_list_item(document, indent, marker, body, extras, images)
    return index


def _write_list_item(
    document: DocumentType,
    indent: str,
    marker: str,
    body: str,
    extras: list[str],
    images: dict[str, bytes],
) -> None:
    ordered = marker[:1].isdigit()
    task, rest = _split_task(body)
    level = min(len(indent.replace("\t", "  ")) // 2, 6)
    hang = _ORDERED_HANG_CM if ordered else _BULLET_HANG_CM
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.left_indent = Cm(hang + 0.75 * level)
    paragraph.paragraph_format.first_line_indent = Cm(-hang)
    if task and ordered:
        prefix = f"{marker} {task.strip()} "
    elif task:
        prefix = task
    elif ordered:
        prefix = f"{marker} "
    else:
        prefix = "• "
    _ink(paragraph.add_run(clean_docx_text(prefix)))
    _write_spans(paragraph, parse_inline(rest), images)
    for extra in extras:
        paragraph.add_run().add_break()
        _write_spans(paragraph, parse_inline(extra), images)


def _write_fence(document: DocumentType, lines: list[str], index: int) -> int:
    marker = _opening_fence(lines[index])
    if marker is None:
        return index + 1
    index += 1
    while index < len(lines) and not _closing_fence(lines[index], marker):
        _write_code_line(document, lines[index])
        index += 1
    if index < len(lines):
        index += 1
    return index


def _write_indented_code(document: DocumentType, lines: list[str], index: int) -> int:
    while index < len(lines) and (_is_indented_code(lines[index]) or not lines[index].strip()):
        if lines[index].strip():
            _write_code_line(document, _strip_code_indent(lines[index]))
        index += 1
    return index


def _write_code_line(document: DocumentType, text: str) -> None:
    paragraph = document.add_paragraph()
    run = paragraph.add_run(clean_docx_text(text))
    _ink(run)
    run.font.name = _CODE_FONT
    run.font.size = Pt(10)


def _write_table(
    document: DocumentType,
    lines: list[str],
    index: int,
    images: dict[str, bytes],
) -> int:
    rows = [_split_cells(lines[index])]
    index += 2
    while index < len(lines) and _is_table_row(lines[index]):
        rows.append(_split_cells(lines[index]))
        index += 1
    width = max(len(row) for row in rows)
    table = document.add_table(rows=len(rows), cols=width)
    table.style = "Table Grid"
    for row_index, row in enumerate(rows):
        for col_index in range(width):
            source = row[col_index] if col_index < len(row) else ""
            paragraph = table.cell(row_index, col_index).paragraphs[0]
            _write_spans(paragraph, parse_inline(source, bold=row_index == 0), images)
    return index


def _write_rule(document: DocumentType) -> None:
    document.add_paragraph()
    paragraph = document.element.body.p_lst[-1]
    properties = paragraph.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "BFBFBF")
    borders.append(bottom)
    properties.append(borders)


def _write_spans(paragraph: Paragraph, spans: list[InlineSpan], images: dict[str, bytes]) -> None:
    if not spans:
        if not paragraph.runs:
            paragraph.add_run("")
        return
    for span in spans:
        if span.image:
            _write_image_span(paragraph, span, images)
            continue
        if span.link:
            add_markdown_hyperlink(paragraph, span)
            continue
        run = paragraph.add_run(clean_docx_text(span.text))
        _ink(run)
        if span.bold:
            run.bold = True
        if span.italic or span.math:
            run.italic = True
        if span.strike:
            run.font.strike = True
        if span.code:
            run.font.name = _CODE_FONT
        elif span.math:
            run.font.name = _MATH_FONT


def _write_image_span(paragraph: Paragraph, span: InlineSpan, images: dict[str, bytes]) -> None:
    data = images.get(span.image)
    if data and _embed_picture(paragraph, data):
        if span.text:
            _ink(paragraph.add_run(clean_docx_text(f" {span.text}")))
        return
    label = _missing_image_label(span)
    if not label:
        return
    _ink(paragraph.add_run(clean_docx_text(label)))
    if span.image and span.image not in label and not _internal_image_url(span.image):
        _ink(paragraph.add_run(clean_docx_text(f" ({span.image})")))


def _missing_image_label(span: InlineSpan) -> str:
    if span.text:
        return span.text
    if _internal_image_url(span.image):
        return ""
    return span.image


def _internal_image_url(url: str) -> bool:
    lowered = (url or "").lower()
    return "/api/temp_images/" in lowered or lowered.startswith("mg:")


def _embed_picture(paragraph: Paragraph, data: bytes) -> bool:
    try:
        paragraph.add_run().add_picture(io.BytesIO(data), width=Cm(_IMAGE_WIDTH_CM))
    except FILE_IO_ERRORS:
        return False
    return True


def _starts_block(lines: list[str], index: int) -> bool:
    line = lines[index]
    if _opening_fence(line) or _is_table(lines, index) or _HEADING_RE.match(line.strip()):
        return True
    if _setext_level(lines, index) is not None or _HR_RE.match(line.strip()):
        return True
    if line.lstrip().startswith(">") or _LIST_RE.match(line) or _is_indented_code(line):
        return True
    if _bold_title(line) is not None:
        return True
    stripped = line.strip()
    return stripped.startswith("$$") or stripped.startswith(r"\[")


def _setext_level(lines: list[str], index: int) -> int | None:
    if index + 1 >= len(lines) or not lines[index].strip():
        return None
    underline = _SETEXT_RE.match(lines[index + 1].strip())
    if underline is None:
        return None
    if _HEADING_RE.match(lines[index].strip()) or _LIST_RE.match(lines[index]):
        return None
    return 1 if underline.group(1).startswith("=") else 2


def _is_table(lines: list[str], index: int) -> bool:
    if index + 1 >= len(lines):
        return False
    return _is_table_row(lines[index]) and _TABLE_SEP_RE.match(lines[index + 1]) is not None


def _is_table_row(line: str) -> bool:
    stripped = line.strip()
    return "|" in stripped and not stripped.startswith("#")


def _split_cells(line: str) -> list[str]:
    """Split a markdown row, keeping `$|a|$` inside one cell."""
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    cells: list[str] = []
    buffer: list[str] = []
    index = 0
    while index < len(body):
        if body.startswith("$$", index):
            end = body.find("$$", index + 2)
            if end == -1:
                buffer.append(body[index:])
                break
            buffer.append(body[index : end + 2])
            index = end + 2
            continue
        if body[index] == "$":
            end = body.find("$", index + 1)
            if end != -1:
                buffer.append(body[index : end + 1])
                index = end + 1
                continue
        if body[index] == "|" and (index == 0 or body[index - 1] != "\\"):
            cells.append("".join(buffer).strip())
            buffer = []
            index += 1
            continue
        buffer.append(body[index])
        index += 1
    cells.append("".join(buffer).strip())
    return cells


def _is_list_continuation(line: str) -> bool:
    if not line.strip() or _LIST_RE.match(line):
        return False
    if _HEADING_RE.match(line.strip()) or _opening_fence(line) or line.lstrip().startswith(">"):
        return False
    return line.startswith((" ", "\t"))


def _is_indented_code(line: str) -> bool:
    if _LIST_RE.match(line):
        return False
    return line.startswith("    ") or line.startswith("\t")


def _strip_code_indent(line: str) -> str:
    if line.startswith("\t"):
        return line[1:]
    if line.startswith("    "):
        return line[4:]
    return line


def _bold_title(line: str) -> str | None:
    match = _BOLD_TITLE_RE.fullmatch(line.strip())
    if match is None:
        return None
    inner = match.group(1).strip()
    if not inner or "**" in inner or len(inner) > 80:
        return None
    return inner


def _is_display_math(text: str, spans: list[InlineSpan]) -> bool:
    stripped = text.strip()
    display = stripped.startswith("$$") or stripped.startswith(r"\[")
    return display and len(spans) == 1 and spans[0].math


def _write_display_math(document: DocumentType, lines: list[str], index: int) -> int | None:
    """Render a multi-line `$$` or `\\[` block. A one-line formula stays inline."""
    stripped = lines[index].strip()
    pair = _display_delimiters(stripped)
    if pair is None or _closed_on_same_line(stripped, pair):
        return None
    opener, closer = pair
    body: list[str] = []
    if stripped != opener:
        body.append(stripped[len(opener) :].strip())
    cursor = index + 1
    while cursor < len(lines):
        current = lines[cursor].strip()
        if current == closer or current.endswith(closer):
            piece = current[: -len(closer)].strip()
            if piece:
                body.append(piece)
            _write_math_paragraph(document, "\n".join(body))
            return cursor + 1
        body.append(lines[cursor])
        cursor += 1
    return None


def _display_delimiters(stripped: str) -> tuple[str, str] | None:
    if stripped.startswith("$$"):
        return "$$", "$$"
    if stripped.startswith(r"\["):
        return r"\[", r"\]"
    return None


def _closed_on_same_line(stripped: str, pair: tuple[str, str]) -> bool:
    opener, closer = pair
    if stripped == opener or len(stripped) < len(opener) + len(closer):
        return False
    return stripped.startswith(opener) and stripped.endswith(closer)


def _write_math_paragraph(document: DocumentType, body: str) -> None:
    linear = linearize_latex(body)
    if not linear:
        return
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _write_spans(paragraph, [InlineSpan(linear, math=True)], {})


def _document_has_text(document: DocumentType) -> bool:
    if any(paragraph.text.strip() for paragraph in document.paragraphs):
        return True
    if document.tables or document.inline_shapes:
        return True
    return False


def _opening_fence(line: str) -> str | None:
    stripped = line.lstrip()
    if stripped.startswith("```"):
        char = "`"
    elif stripped.startswith("~~~"):
        char = "~"
    else:
        return None
    count = 0
    for item in stripped:
        if item != char:
            break
        count += 1
    if count < 3:
        return None
    return char * count


def _closing_fence(line: str, opener: str) -> bool:
    stripped = line.strip()
    return bool(stripped) and len(stripped) >= len(opener) and set(stripped) == {opener[0]}


def _split_task(body: str) -> tuple[str, str]:
    if body.startswith("[ ] "):
        return "[ ] ", body[4:]
    if body.startswith("[x] ") or body.startswith("[X] "):
        return "[x] ", body[4:]
    return "", body
