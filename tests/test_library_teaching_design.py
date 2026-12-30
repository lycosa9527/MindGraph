"""Teaching-design file validation for My library."""

from services.mindmate.library_teaching_design import (
    MAX_TEACHING_DESIGNS_PER_USER,
    is_teaching_design_docx,
    sanitize_teaching_design_filename,
    sanitize_teaching_design_source_id,
    sanitize_teaching_design_title,
    teaching_design_content_disposition,
)


def test_detect_teaching_design_docx_reads_magic_bytes() -> None:
    """DOCX payloads are accepted; other bytes are rejected."""
    assert is_teaching_design_docx(b"PK\x03\x04") is True
    assert is_teaching_design_docx(b"%PDF-1.4") is False
    assert is_teaching_design_docx(b"not-a-file") is False


def test_teaching_design_library_cap() -> None:
    """The library keeps a bounded number of archived teaching designs."""
    assert MAX_TEACHING_DESIGNS_PER_USER == 200


def test_sanitize_teaching_design_names() -> None:
    """Filenames keep the docx extension and titles fall back to the stem."""
    assert sanitize_teaching_design_filename("光合作用/教学设计") == "光合作用-教学设计.docx"
    assert sanitize_teaching_design_title("", "circle.docx") == "circle"
    assert sanitize_teaching_design_source_id("  msg-1  ") == "msg-1"
    assert sanitize_teaching_design_source_id("   ") is None
    header = teaching_design_content_disposition("教学设计.docx")
    assert "filename*=UTF-8''" in header
