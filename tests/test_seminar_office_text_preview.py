"""Seminar Office text fallback when LibreOffice is not installed."""

from __future__ import annotations

import zipfile
from pathlib import Path
from xml.etree import ElementTree

from docx import Document
from openpyxl import Workbook
from pptx import Presentation

from services.features.mindmate_seminar.office_text_preview import office_text_preview


def test_office_text_preview_docx(tmp_path: Path) -> None:
    """Word files yield paragraph text."""
    path = tmp_path / "notes.docx"
    document = Document()
    document.add_paragraph("资源预览正文")
    document.save(str(path))
    assert "资源预览正文" in office_text_preview(path, "notes.docx")


def test_office_text_preview_pptx(tmp_path: Path) -> None:
    """PowerPoint files yield slide text."""
    path = tmp_path / "deck.pptx"
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[0])
    title = slide.shapes.title
    assert title is not None
    title.text = "第一页标题"
    deck.save(str(path))
    assert "第一页标题" in office_text_preview(path, "deck.pptx")


def test_office_text_preview_xlsx(tmp_path: Path) -> None:
    """Spreadsheets yield cell values."""
    path = tmp_path / "sheet.xlsx"
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet["A1"] = "指标"
    sheet["B1"] = "分值"
    sheet["A2"] = "课堂"
    sheet["B2"] = 12
    book.save(path)
    text = office_text_preview(path, "sheet.xlsx")
    assert "指标" in text
    assert "课堂" in text


def test_office_text_preview_reads_nested_document_xml(tmp_path: Path) -> None:
    """A text box is its own line and is not repeated on the outer paragraph."""
    document_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p>
      <w:r><w:t>前</w:t></w:r>
      <w:r>
        <w:txbxContent>
          <w:p><w:r><w:t>框&#x2014;内</w:t></w:r></w:p>
        </w:txbxContent>
      </w:r>
      <w:r><w:t>后</w:t></w:r>
    </w:p>
  </w:body>
</w:document>
"""
    path = tmp_path / "box.docx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document_xml)
    assert office_text_preview(path, "从服务器中部署MindGraph.docx") == "前后\n框—内"


def _inject_textbox(path: Path, label: str) -> None:
    """Nest a Word text box inside the first paragraph of a real docx."""
    word_ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    with zipfile.ZipFile(path) as archive:
        blobs = {name: archive.read(name) for name in archive.namelist()}
    root = ElementTree.fromstring(blobs["word/document.xml"])
    paragraph = next(root.iter(f"{{{word_ns}}}p"))
    paragraph.append(
        ElementTree.fromstring(
            f'<w:r xmlns:w="{word_ns}"><w:txbxContent><w:p><w:r><w:t>{label}</w:t></w:r></w:p></w:txbxContent></w:r>'
        )
    )
    blobs["word/document.xml"] = ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(path, "w") as archive:
        for name, blob in blobs.items():
            archive.writestr(name, blob)


def test_office_text_preview_keeps_text_box_when_body_extracts(tmp_path: Path) -> None:
    """python-docx drops text boxes; the preview still shows them once."""
    path = tmp_path / "notes.docx"
    document = Document()
    document.add_paragraph("正文之前")
    document.save(str(path))
    _inject_textbox(path, "文本框正文")
    body = "\n".join(paragraph.text for paragraph in Document(str(path)).paragraphs)
    assert "正文之前" in body
    assert "文本框正文" not in body
    text = office_text_preview(path, "notes.docx")
    assert "正文之前" in text
    assert text.count("文本框正文") == 1


def test_office_text_preview_rejects_garbage(tmp_path: Path) -> None:
    """Corrupt OOXML does not raise out of the fallback."""
    path = tmp_path / "broken.docx"
    path.write_bytes(b"PK fake")
    assert office_text_preview(path, "broken.docx") == ""


def test_office_text_preview_skips_legacy_doc(tmp_path: Path) -> None:
    """Legacy .doc stays on the LibreOffice path."""
    path = tmp_path / "legacy.doc"
    path.write_bytes(b"\xd0\xcf\x11\xe0" + b"\x00" * 32)
    assert office_text_preview(path, "legacy.doc") == ""
