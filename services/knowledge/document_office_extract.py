"""OOXML / CSV text extraction helpers for DocumentProcessor.

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import csv
import zlib
from collections.abc import Iterator
from typing import Any, List, Optional
from zipfile import BadZipFile

from services.knowledge.markdown_tables import rows_to_markdown_table, sheet_to_markdown
from services.utils.error_types import FILE_IO_ERRORS


_docx_errors: tuple[type[Exception], ...] = (
    BadZipFile,
    zlib.error,
    KeyError,
    IndexError,
    AttributeError,
    TypeError,
    RuntimeError,
)
try:
    from docx.exceptions import PythonDocxError
    from docx.opc.exceptions import OpcError
    from docx.oxml.exceptions import XmlchemyError
    from lxml.etree import XMLSyntaxError
except ImportError:
    pass
else:
    _docx_errors += (PythonDocxError, OpcError, XmlchemyError, XMLSyntaxError)


def iter_docx_blocks(document_cls: Any, file_path: str, *, include_styles: bool = False) -> Iterator[tuple[str, str]]:
    """Yield Markdown and optional paragraph style in Word body order."""
    try:
        doc = document_cls(file_path)
        for block in doc.iter_inner_content():
            style_name = ""
            if hasattr(block, "rows"):
                rows = [[cell.text for cell in row.cells] for row in block.rows]
                text = rows_to_markdown_table(rows)
            else:
                text = block.text.strip()
                if text and include_styles:
                    style_name = getattr(block.style, "name", "") or ""
            if text:
                yield text, style_name
    except _docx_errors as exc:
        raise ValueError("Invalid DOCX document") from exc


def extract_docx_markdown(document_cls: Any, file_path: str) -> str:
    """Extract paragraphs and tables from a DOCX as markdown."""
    return "\n\n".join(text for text, _ in iter_docx_blocks(document_cls, file_path))


def extract_pptx_markdown(presentation_cls: Any, file_path: str) -> str:
    """Extract slide shape text and speaker notes as markdown."""
    presentation = presentation_cls(file_path)
    parts: List[str] = []
    for index, slide in enumerate(presentation.slides, start=1):
        slide_parts: List[str] = []
        for shape in slide.shapes:
            shape_text = getattr(shape, "text", None)
            if shape_text and str(shape_text).strip():
                slide_parts.append(str(shape_text).strip())
        notes_text = _slide_notes_text(slide)
        if notes_text:
            slide_parts.append(f"*Notes:* {notes_text}")
        if slide_parts:
            parts.append(f"## Slide {index}\n\n" + "\n\n".join(slide_parts))
    return "\n\n".join(parts)


def _slide_notes_text(slide: Any) -> str:
    """Return speaker notes for a slide, if present."""
    try:
        notes_slide = slide.notes_slide
    except (AttributeError, ValueError, KeyError):
        return ""
    if notes_slide is None:
        return ""
    frame = getattr(notes_slide, "notes_text_frame", None)
    if frame is None:
        return ""
    text = getattr(frame, "text", "") or ""
    return str(text).strip()


def extract_xlsx_markdown(load_workbook: Any, file_path: str) -> str:
    """Extract workbook sheets as markdown tables."""
    workbook = load_workbook(file_path, read_only=True, data_only=True)
    parts: List[str] = []
    try:
        for sheet_name in workbook.sheetnames:
            sheet = workbook[sheet_name]
            rows = list(sheet.iter_rows(values_only=True))
            section = sheet_to_markdown(str(sheet_name), rows)
            if section:
                parts.append(section)
    finally:
        workbook.close()
    return "\n\n".join(parts)


def extract_csv_markdown(file_path: str) -> str:
    """Parse a CSV file into a markdown table."""
    encodings = ("utf-8-sig", "utf-8", "gbk", "gb2312", "latin-1")
    last_error: Optional[Exception] = None
    for encoding in encodings:
        try:
            with open(file_path, "r", encoding=encoding, newline="") as handle:
                sample = handle.read(4096)
                handle.seek(0)
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
                except csv.Error:
                    dialect = csv.excel
                reader = csv.reader(handle, dialect)
                rows = list(reader)
            table = rows_to_markdown_table(rows)
            if not table:
                raise ValueError("CSV file contains no data rows")
            return table
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        except FILE_IO_ERRORS as exc:
            last_error = exc
            continue
    raise ValueError(f"Failed to parse CSV: {last_error}")
