"""Rasterize a student-drawing PDF so the vision diagram reader can see layout.

Text OCR alone cannot recover circles, braces, branches, or relationship lines.
The first page is rendered to PNG and then sent through the same image path as
a photographed drawing.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import pymupdf

from services.utils.error_types import FILE_IO_ERRORS

PDF_CONTENT_TYPE = "application/pdf"
PDF_MAGIC = b"%PDF"
# 144 DPI keeps handwriting readable without oversized vision payloads.
_PDF_RENDER_DPI = 144
_PDF_RENDER_ZOOM = _PDF_RENDER_DPI / 72.0
# Match the photographed-drawing vision upload long-edge budget.
_PDF_RENDER_MAX_LONG_EDGE = 1600


def is_pdf_bytes(raw: bytes) -> bool:
    """True when the upload starts with the PDF file signature."""
    return raw.startswith(PDF_MAGIC)


def _page_render_zoom(page: pymupdf.Page) -> float:
    """Keep 144 DPI unless the long edge would exceed the vision photo budget."""
    zoom = _PDF_RENDER_ZOOM
    long_edge = max(float(page.rect.width), float(page.rect.height)) * zoom
    if long_edge > _PDF_RENDER_MAX_LONG_EDGE:
        page_long_edge = max(float(page.rect.width), float(page.rect.height))
        zoom = _PDF_RENDER_MAX_LONG_EDGE / page_long_edge
    return zoom


def rasterize_pdf_first_page_png(pdf_bytes: bytes) -> bytes:
    """Render page 0 of a PDF to PNG bytes for vision diagram import."""
    if not pdf_bytes:
        raise ValueError("Empty file")
    if not is_pdf_bytes(pdf_bytes):
        raise ValueError("Invalid PDF")
    try:
        document = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except FILE_IO_ERRORS as exc:
        raise ValueError("Invalid PDF") from exc
    reject_reason = ""
    png_bytes = b""
    try:
        if document.needs_pass:
            reject_reason = "Invalid PDF"
        elif document.page_count < 1:
            reject_reason = "PDF has no pages"
        else:
            page = document.load_page(0)
            zoom = _page_render_zoom(page)
            matrix = pymupdf.Matrix(zoom, zoom)
            pixmap = page.get_pixmap(matrix=matrix, alpha=False)
            png_bytes = pixmap.tobytes("png")
    except FILE_IO_ERRORS as exc:
        raise ValueError("Invalid PDF") from exc
    finally:
        document.close()
    if reject_reason:
        raise ValueError(reject_reason)
    if not png_bytes:
        raise ValueError("Invalid PDF")
    return png_bytes
