"""Readable Office text when LibreOffice PDF conversion is unavailable.

Used by seminar resource preview so Word / PowerPoint / Excel still open
in the room without soffice.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import importlib
import logging
import zipfile
from pathlib import Path
from xml.etree import ElementTree
from zipfile import BadZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError as DocxPackageNotFoundError
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from pptx import Presentation

from services.knowledge.document_office_extract import (
    extract_docx_markdown,
    extract_pptx_markdown,
    extract_xlsx_markdown,
)
from services.utils.error_types import FILE_IO_ERRORS


def _pptx_package_not_found_error() -> type[BaseException]:
    """python-pptx does not always export PackageNotFoundError."""
    try:
        module = importlib.import_module("pptx.opc.exceptions")
    except ImportError:
        return type("PptxPackageNotFoundError", (Exception,), {})
    loaded = getattr(module, "PackageNotFoundError", None)
    if isinstance(loaded, type) and issubclass(loaded, BaseException):
        return loaded
    return type("PptxPackageNotFoundError", (Exception,), {})


PptxPackageNotFoundError = _pptx_package_not_found_error()

logger = logging.getLogger(__name__)

_TEXT_PREVIEW_ERRORS: tuple[type[BaseException], ...] = FILE_IO_ERRORS + (
    TypeError,
    KeyError,
    BadZipFile,
    DocxPackageNotFoundError,
    PptxPackageNotFoundError,
    InvalidFileException,
)
_OOXML_READ_ERRORS: tuple[type[BaseException], ...] = FILE_IO_ERRORS + (
    KeyError,
    BadZipFile,
    ElementTree.ParseError,
)

_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_S_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _text_belongs_to_paragraph(
    node: ElementTree.Element,
    para: ElementTree.Element,
    para_tag: str,
    parent_of: dict[ElementTree.Element, ElementTree.Element],
) -> bool:
    """True when ``node`` is not inside a paragraph nested under ``para``."""
    owner = parent_of.get(node)
    while owner is not None and owner is not para:
        if owner.tag == para_tag:
            return False
        owner = parent_of.get(owner)
    return owner is para


def _paragraph_is_nested(
    para: ElementTree.Element,
    para_tag: str,
    parent_of: dict[ElementTree.Element, ElementTree.Element],
) -> bool:
    """True when ``para`` sits inside another paragraph, as a text box does."""
    owner = parent_of.get(para)
    while owner is not None:
        if owner.tag == para_tag:
            return True
        owner = parent_of.get(owner)
    return False


def _line_for_paragraph(
    para: ElementTree.Element,
    para_tag: str,
    text_tag: str,
    parent_of: dict[ElementTree.Element, ElementTree.Element],
) -> str:
    """Text runs that belong to ``para`` and not to a paragraph nested inside it."""
    parts = [
        node.text or "" for node in para.iter(text_tag) if _text_belongs_to_paragraph(node, para, para_tag, parent_of)
    ]
    return "".join(parts).strip()


def _paragraph_lines(blob: bytes, para_tag: str, text_tag: str) -> str:
    """Join each paragraph's own text runs, including runs inside text boxes."""
    root = ElementTree.fromstring(blob)
    parent_of = {child: node for node in root.iter() for child in node}
    lines: list[str] = []
    for para in root.iter(para_tag):
        line = _line_for_paragraph(para, para_tag, text_tag, parent_of)
        if line:
            lines.append(line)
    return "\n".join(lines)


def _docx_xml_lines(source: Path) -> tuple[str, list[str]]:
    """All document lines, plus the nested ones python-docx does not return."""
    with zipfile.ZipFile(source) as archive:
        blob = archive.read("word/document.xml")
    root = ElementTree.fromstring(blob)
    parent_of = {child: node for node in root.iter() for child in node}
    para_tag = f"{_W_NS}p"
    text_tag = f"{_W_NS}t"
    all_lines: list[str] = []
    nested: list[str] = []
    for para in root.iter(para_tag):
        line = _line_for_paragraph(para, para_tag, text_tag, parent_of)
        if not line:
            continue
        all_lines.append(line)
        if _paragraph_is_nested(para, para_tag, parent_of):
            nested.append(line)
    return "\n".join(all_lines), nested


def _with_docx_textboxes(structured: str, plain: str, nested: list[str]) -> str:
    """Keep library text, and add text-box lines it skipped."""
    if not structured:
        return plain
    present = {line.strip() for line in structured.splitlines() if line.strip()}
    extra = [line for line in nested if line not in present]
    if not extra:
        return structured
    return f"{structured}\n\n" + "\n".join(extra)


def _ooxml_plain_text(source: Path, suffix: str) -> str:
    """Read slide or spreadsheet XML when the Office library returns nothing."""
    if suffix not in {".pptx", ".xlsx"}:
        return ""
    with zipfile.ZipFile(source) as archive:
        if suffix == ".pptx":
            names = [
                name for name in archive.namelist() if name.startswith("ppt/slides/slide") and name.endswith(".xml")
            ]
            chunks: list[str] = []
            for name in sorted(names):
                text = _paragraph_lines(archive.read(name), f"{_A_NS}p", f"{_A_NS}t")
                if text:
                    chunks.append(text)
            return "\n\n".join(chunks)
        blob = archive.read("xl/sharedStrings.xml")
        return _paragraph_lines(blob, f"{_S_NS}si", f"{_S_NS}t")


def _structured_office_text(source: Path, suffix: str) -> str:
    """Markdown extract from the Office libraries."""
    if suffix == ".docx":
        return extract_docx_markdown(Document, str(source)).strip()
    if suffix == ".pptx":
        return extract_pptx_markdown(Presentation, str(source)).strip()
    if suffix == ".xlsx":
        return extract_xlsx_markdown(load_workbook, str(source)).strip()
    return ""


def office_text_preview(source: Path, filename: str) -> str:
    """Return markdown-ish text for an OOXML seminar file, or empty on failure."""
    suffix = (Path(filename).suffix or source.suffix).lower()
    text = ""
    try:
        text = _structured_office_text(source, suffix)
    except _TEXT_PREVIEW_ERRORS as exc:
        logger.warning(
            "[SeminarFiles] text preview failed file=%s err=%s",
            filename,
            type(exc).__name__,
        )
    if suffix == ".docx":
        try:
            plain, nested = _docx_xml_lines(source)
        except _OOXML_READ_ERRORS as exc:
            logger.warning(
                "[SeminarFiles] text preview failed file=%s err=%s",
                filename,
                type(exc).__name__,
            )
            return text
        return _with_docx_textboxes(text, plain, nested)
    if text:
        return text
    try:
        return _ooxml_plain_text(source, suffix).strip()
    except _OOXML_READ_ERRORS as exc:
        logger.warning(
            "[SeminarFiles] text preview failed file=%s err=%s",
            filename,
            type(exc).__name__,
        )
        return ""
