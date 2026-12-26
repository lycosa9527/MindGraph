"""Rasterize student-drawing PDFs for vision diagram import."""

from __future__ import annotations

import pymupdf
import pytest

from services.knowledge.conversation_diagram_pdf import (
    is_pdf_bytes,
    rasterize_pdf_first_page_png,
)


def _one_page_pdf() -> bytes:
    """Build a tiny PDF with a drawn rectangle, like a scanned worksheet page."""
    document = pymupdf.open()
    page = document.new_page(width=300, height=200)
    page.draw_rect(pymupdf.Rect(40, 40, 260, 160), color=(0, 0, 0), width=2)
    page.insert_text((70, 110), "Photosynthesis")
    pdf_bytes = document.tobytes()
    document.close()
    return pdf_bytes


def test_is_pdf_bytes() -> None:
    """PDF signature is required before rasterize."""
    assert is_pdf_bytes(b"%PDF-1.4")
    assert not is_pdf_bytes(b"\x89PNG")


def test_rasterize_pdf_first_page_png() -> None:
    """First page becomes a PNG the vision reader can inspect."""
    png_bytes = rasterize_pdf_first_page_png(_one_page_pdf())
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    pixmap = pymupdf.Pixmap(png_bytes)
    assert pixmap.width > 0
    assert pixmap.height > 0


def test_rasterize_pdf_caps_long_edge_for_vision() -> None:
    """Landscape pages stay within the photographed-drawing vision budget."""
    document = pymupdf.open()
    page = document.new_page(width=841.89, height=595.28)
    page.draw_rect(pymupdf.Rect(40, 40, 800, 540), color=(0, 0, 0), width=2)
    pdf_bytes = document.tobytes()
    document.close()

    png_bytes = rasterize_pdf_first_page_png(pdf_bytes)
    pixmap = pymupdf.Pixmap(png_bytes)
    assert max(pixmap.width, pixmap.height) <= 1600
    assert pixmap.width == 1600


def test_rasterize_pdf_rejects_invalid_bytes() -> None:
    """Non-PDF bodies raise ValueError."""
    with pytest.raises(ValueError, match="Invalid PDF"):
        rasterize_pdf_first_page_png(b"not-a-pdf")
    with pytest.raises(ValueError, match="Empty file"):
        rasterize_pdf_first_page_png(b"")


def test_rasterize_pdf_rejects_encrypted_pdf() -> None:
    """Password-protected drawings cannot be rasterized for vision."""
    document = pymupdf.open()
    page = document.new_page(width=300, height=200)
    page.insert_text((70, 110), "secret")
    encrypt_flag = getattr(pymupdf, "PDF_ENCRYPT_AES_256")
    pdf_bytes = document.tobytes(
        encryption=encrypt_flag,
        user_pw="pw",
        owner_pw="pw",
    )
    document.close()
    with pytest.raises(ValueError, match="Invalid PDF"):
        rasterize_pdf_first_page_png(pdf_bytes)
