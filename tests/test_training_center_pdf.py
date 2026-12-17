"""The certificate download is a real PDF with the holder and the number on it."""

import runpy
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pytest
import qrcode
from PIL import Image, ImageFont
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError

from alembic.migration import MigrationContext
from alembic.operations import Operations
from services.features.certification.bank_seed import SEED_EXAM_ID
from services.features.certification.numbers import make_certificate_number
from services.features.training_center import pdf
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.pdf import build_certificate_pdf


def test_certificate_design_migration() -> None:
    """Existing numbers, including revoked ones, keep their original wording and identity."""
    path = Path(__file__).resolve().parents[1] / "alembic/versions/rev_0202_mindschool_certificate_design.py"
    revision = runpy.run_path(str(path))
    engine = create_engine("sqlite://")
    with engine.begin() as db, Operations.context(MigrationContext.configure(db)):
        db.exec_driver_sql("CREATE TABLE training_center_settings (id TEXT, certificate_title TEXT, issuer_name TEXT)")
        db.exec_driver_sql("INSERT INTO training_center_settings VALUES ('default', 'Title', 'Issuer')")
        db.exec_driver_sql("CREATE TABLE cert_certificates (exam_id TEXT, public_number TEXT, status TEXT)")
        db.exec_driver_sql(
            "INSERT INTO cert_certificates VALUES (?, 'MG-T-0000-00000', 'revoked'), ('other', 'other', 'active')",
            (SEED_EXAM_ID,),
        )
        revision["upgrade"]()
        assert db.exec_driver_sql("SELECT template_id, serial_prefix FROM training_center_settings").one() == (
            "classic",
            "MG-T",
        )
        db.exec_driver_sql("UPDATE training_center_settings SET certificate_title='Changed'")
        assert db.exec_driver_sql(
            "SELECT public_number, status, certificate_title, issuer_name, template_id FROM cert_certificates "
            "ORDER BY public_number"
        ).all() == [
            ("MG-T-0000-00000", "revoked", "Title", "Issuer", "classic"),
            ("other", "active", None, None, None),
        ]
        revision["downgrade"]()
        assert db.exec_driver_sql("SELECT * FROM cert_certificates WHERE status='revoked'").one() == (
            SEED_EXAM_ID,
            "MG-T-0000-00000",
            "revoked",
        )
    engine.dispose()


def test_serial_migration_preserves_numbers_and_uniqueness() -> None:
    """Allow the longest new number without rewriting or truncating any old ones."""
    path = Path(__file__).resolve().parents[1] / "alembic/versions/rev_0203_certificate_serial_length.py"
    revision = runpy.run_path(str(path))
    engine = create_engine("sqlite://")
    with engine.begin() as db, Operations.context(MigrationContext.configure(db)):
        # Match revision 0185's table constraint and separately named unique index.
        db.exec_driver_sql(
            "CREATE TABLE cert_certificates (public_number VARCHAR(20) NOT NULL, UNIQUE (public_number))"
        )
        db.exec_driver_sql(
            "CREATE UNIQUE INDEX ix_cert_certificates_public_number ON cert_certificates (public_number)"
        )
        db.exec_driver_sql("INSERT INTO cert_certificates VALUES ('MG-T-0000-00000')")
        revision["upgrade"]()
        assert str(inspect(db).get_columns("cert_certificates")[0]["type"]) == "VARCHAR(24)"
        assert inspect(db).get_unique_constraints("cert_certificates")[0]["column_names"] == ["public_number"]
        assert inspect(db).get_indexes("cert_certificates")[0]["unique"]
        with pytest.raises(IntegrityError):
            db.exec_driver_sql("INSERT INTO cert_certificates VALUES ('MG-T-0000-00000')")
        number = make_certificate_number("ABCDEFGH")
        db.exec_driver_sql("INSERT INTO cert_certificates VALUES (?)", (number,))
        with pytest.raises(RuntimeError, match="20-character"):
            revision["downgrade"]()
        assert db.exec_driver_sql("SELECT public_number FROM cert_certificates ORDER BY public_number").all() == [
            (number,),
            ("MG-T-0000-00000",),
        ]
        db.exec_driver_sql("DELETE FROM cert_certificates WHERE public_number = ?", (number,))
        revision["downgrade"]()
        assert str(inspect(db).get_columns("cert_certificates")[0]["type"]) == "VARCHAR(20)"
        assert db.exec_driver_sql("SELECT public_number FROM cert_certificates").scalar_one() == "MG-T-0000-00000"
    engine.dispose()


def test_certificate_pdf_starts_with_the_pdf_header(monkeypatch: pytest.MonkeyPatch) -> None:
    """Render with Pillow's bundled font so a clean checkout needs no COS access."""
    monkeypatch.setenv("EXTERNAL_BASE_URL", "http://school.example.org/api/")
    number = make_certificate_number("ABCDEFGH")
    with (
        patch.object(qrcode.QRCode, "add_data", autospec=True, side_effect=qrcode.QRCode.add_data) as encode,
        patch.object(pdf, "ensure_font_cached_from_cos", return_value="offline.ttf") as cache,
        patch.object(pdf, "ImageFont") as fonts,
    ):
        fonts.truetype.side_effect = lambda _path, size: ImageFont.load_default(size=size)
        payload = build_certificate_pdf(
            title="人工智能素养培训证书",
            holder_name="林晓",
            number=number,
            issued_on="2026-12-14",
            hours_label="完成学时  1.5",
            issuer="W" * 80,
        )
    assert encode.call_args.args[1] == f"https://school.example.org/certificate/{number}"
    assert {call.args[0] for call in cache.call_args_list} == {"NotoSansSC-Regular.ttf", "NotoSansSC-Bold.ttf"}
    assert payload.startswith(b"%PDF-1.4")
    assert b"%%EOF" in payload
    assert len(payload) > 10_000


def test_sample_pdf_uses_the_same_artwork_as_each_preview(monkeypatch: pytest.MonkeyPatch) -> None:
    """The sample shown before saving matches the actual PDF, including the sample mark."""
    monkeypatch.delenv("EXTERNAL_BASE_URL", raising=False)
    with (
        patch.object(qrcode.QRCode, "add_data", autospec=True, side_effect=qrcode.QRCode.add_data) as encode,
        patch.object(pdf, "ensure_font_cached_from_cos", return_value="offline.ttf"),
        patch.object(pdf, "ImageFont") as fonts,
    ):
        fonts.truetype.side_effect = lambda _path, size: ImageFont.load_default(size=size)
        samples = set()
        for template in ("classic", "blueprint", "jade"):
            image = pdf.certificate_sample(
                title="Training", issuer="School", template_id=template, serial_prefix="MS", pdf=False
            )
            document = pdf.certificate_sample(
                title="Training", issuer="School", template_id=template, serial_prefix="MS", pdf=True
            )
            assert image in document
            with Image.open(BytesIO(image)) as sheet:
                assert sheet.size == (1754, 1240)
                assert sheet.format == "JPEG"
            samples.add(image)
        assert len(samples) == 3
        assert encode.call_count == 6
        assert {call.args[1] for call in encode.call_args_list} == {"https://www.mindspringedu.com/certificate/sample"}


def test_missing_certificate_font_is_a_service_error() -> None:
    """Do not return a broken PDF or claim the student's progress is incomplete."""
    with (
        patch.object(pdf, "ensure_font_cached_from_cos", return_value=None),
        pytest.raises(TrainingCenterError, match="certificate_unavailable"),
    ):
        build_certificate_pdf(
            title="证书",
            holder_name="林晓",
            number="MG-T-1001",
            issued_on="2026-12-14",
            hours_label="学时",
            issuer="学校",
        )
