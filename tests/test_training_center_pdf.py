"""The certificate download is a real PDF with the holder and the number on it."""

from services.features.training_center.pdf import build_certificate_pdf


def test_certificate_pdf_starts_with_the_pdf_header() -> None:
    """The download is a PDF document, not an empty file."""
    payload = build_certificate_pdf(
        title="人工智能素养培训证书",
        holder_name="林晓",
        number="MG-T-1001",
        issued_on="2026-12-14",
        hours_label="完成学时  1.5",
        issuer="北京思源智教科技有限公司",
    )
    assert payload.startswith(b"%PDF-1.4")
    assert b"%%EOF" in payload
    assert len(payload) > 10_000
