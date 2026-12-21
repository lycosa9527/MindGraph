"""Learning-sheet file validation for My library."""

from services.diagram.library_learning_sheet import (
    MAX_LEARNING_SHEETS_PER_USER,
    detect_learning_sheet_format,
    learning_sheet_content_disposition,
    sanitize_learning_sheet_filename,
    sanitize_learning_sheet_title,
)


def test_detect_learning_sheet_format_reads_magic_bytes() -> None:
    """PDF and DOCX payloads are accepted; other bytes are rejected."""
    assert detect_learning_sheet_format(b"%PDF-1.4", "sheet.pdf") == "pdf"
    assert detect_learning_sheet_format(b"PK\x03\x04", "sheet.docx") == "docx"
    assert detect_learning_sheet_format(b"%PDF-1.4", "sheet") == "pdf"
    assert detect_learning_sheet_format(b"not-a-file", "sheet.pdf") is None
    assert detect_learning_sheet_format(b"%PDF-1.4", "sheet.docx") is None


def test_learning_sheet_library_holds_pdf_and_docx_pairs() -> None:
    """Each export stores a PDF and a DOCX, so the cap covers 200 pairs."""
    assert MAX_LEARNING_SHEETS_PER_USER == 400


def test_sanitize_learning_sheet_names() -> None:
    """Filenames keep the matching extension and titles fall back to the stem."""
    assert sanitize_learning_sheet_filename("光合作用/复习", "pdf") == "光合作用-复习.pdf"
    assert sanitize_learning_sheet_title("", "circle.pdf") == "circle"
    header = learning_sheet_content_disposition("学习单.pdf")
    assert "filename*=UTF-8''" in header
