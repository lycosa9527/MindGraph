"""Content preservation across extraction, section cutting and staged OSS uploads."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch
from zipfile import ZipFile

import pytest
from docx import Document

from models.domain.knowledge_space import KnowledgeDocument
from services.knowledge import vibeflow_cut, vibeflow_store
from services.knowledge.document_cleaner import DocumentCleaner
from services.knowledge.document_office_extract import extract_docx_markdown
from services.knowledge.document_processing import extract_and_clean_text
from services.knowledge.document_processor import DocumentProcessor
from services.knowledge.document_structure import StructureHeading, extract_docx_headings
from services.knowledge.vibeflow_cut import VibeflowPiece, build_vibeflow_pieces


def test_repeated_numbers_keep_all_parts_in_manifest_order() -> None:
    """A repeated label resumes after all parts of the previous section with that label."""
    headings = [StructureHeading(title, 1) for title in ("1 North", "2 East", "1 South")]
    bodies = ["N" * 440, "E" * 180, "S" * 160]
    text = "\n".join(f"{heading.title}\n{body}" for heading, body in zip(headings, bodies, strict=True))
    with patch.object(vibeflow_cut, "EMBED_TOKEN_LIMIT", 80):
        pieces = build_vibeflow_pieces(text, headings)

    bucket = MagicMock()
    with (
        patch.object(vibeflow_store, "oss_credentials_configured", return_value=True),
        patch.object(vibeflow_store, "get_oss_bucket", return_value=bucket),
    ):
        assert vibeflow_store.upload_pieces(1, 2, 3, pieces, "revision")
    objects = {call.args[0]: call.args[1].decode() for call in bucket.put_object.call_args_list}
    manifest = json.loads(objects.pop(vibeflow_store.toc_object_key(1, 2, 3, "revision")))
    assert [(entry["section_number"], entry["index"]) for entry in manifest] == [
        ("1", 1),
        ("1", 2),
        ("2", 1),
        ("1", 3),
    ]
    assert len(objects) == len(manifest)
    assert [objects[entry["key"]] for entry in manifest] == [
        "# 1 North\n\n" + "N" * 320,
        "# 1 North\n\n" + "N" * 120,
        "# 2 East\n\n" + bodies[1],
        "# 1 South\n\n" + bodies[2],
    ]


def test_outline_folder_does_not_overwrite_preamble() -> None:
    """A heading whose slug is document shares the preamble's ordinal sequence."""
    headings = [StructureHeading(title, 1) for title in ("Document", "Other", "End")]
    text = "Cover\n" + "\n".join(heading.title + "\n" + "x" * 300 for heading in headings)
    pieces = build_vibeflow_pieces(text, headings)
    assert [(piece.section_number, piece.index) for piece in pieces[:2]] == [("document", 1), ("document", 2)]


def test_duplicate_piece_keys_refused_before_upload() -> None:
    """A caller supplying duplicate ordinals cannot silently overwrite an object."""
    pieces = [VibeflowPiece("1", "First", "A", 1), VibeflowPiece("1", "Second", "B", 1)]
    with (
        patch.object(vibeflow_store, "oss_credentials_configured", return_value=True),
        patch.object(vibeflow_store, "get_oss_bucket") as bucket,
    ):
        assert not vibeflow_store.upload_pieces(1, 2, 3, pieces, "revision")
    bucket.assert_not_called()


@pytest.mark.asyncio
async def test_docx_table_only_document_reaches_windows(tmp_path: Path) -> None:
    """Table-only files should produce the same Markdown as ordinary Office extraction."""
    path = tmp_path / "table.docx"
    doc = Document()
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Teacher"
    table.cell(0, 1).text = "A|B"
    doc.save(str(path))
    document = KnowledgeDocument(file_path=str(path), file_type=DocumentProcessor.MIME_DOCX)
    text, pages, headings = await extract_and_clean_text(DocumentProcessor(), DocumentCleaner(), document, None)
    assert pages is None and not headings
    assert text == extract_docx_markdown(Document, str(path))
    assert r"| Teacher | A\|B |" in text
    assert [piece.text for piece in build_vibeflow_pieces(text, headings)] == [text]


@pytest.mark.asyncio
async def test_numeric_table_does_not_require_a_detectable_language(tmp_path: Path) -> None:
    """An all-numeric table has no language features but still has publishable content."""
    path = tmp_path / "numbers.docx"
    doc = Document()
    table = doc.add_table(rows=2, cols=1)
    table.cell(0, 0).text = "123"
    table.cell(1, 0).text = "456"
    doc.save(str(path))
    document = KnowledgeDocument(file_path=str(path), file_type=DocumentProcessor.MIME_DOCX)
    text, _, headings = await extract_and_clean_text(DocumentProcessor(), DocumentCleaner(), document, None)
    assert document.language is None
    assert [piece.text for piece in build_vibeflow_pieces(text, headings)] == ["| 123 |\n| --- |\n| 456 |"]


@pytest.mark.asyncio
@pytest.mark.parametrize("remove_urls", [False, True])
async def test_docx_cuts_use_cleaned_block_offsets(tmp_path: Path, remove_urls: bool) -> None:
    """Even repeated title text and length-changing cleaning must not move section boundaries."""
    path = tmp_path / "ordered.docx"
    doc = Document()
    doc.add_paragraph("   Preface     https://example.com   ")
    doc.add_heading("1    First", level=1)
    doc.add_paragraph("before     " * 50)
    table = doc.add_table(rows=2, cols=1)
    table.cell(0, 0).text = "2 Second"
    table.cell(1, 0).text = "cell     value"
    doc.add_paragraph("after")
    doc.add_heading("2 Second", level=2)
    doc.add_paragraph("middle    " * 50)
    doc.add_heading("3 Last", level=1)
    doc.add_paragraph("last body")
    doc.save(str(path))

    rules = None
    if remove_urls:
        rules = {"rules": {"pre_processing_rules": [{"id": "remove_urls_emails", "enabled": True}]}}
    document = KnowledgeDocument(file_path=str(path), file_type=DocumentProcessor.MIME_DOCX)
    text, _, headings = await extract_and_clean_text(DocumentProcessor(), DocumentCleaner(), document, rules)
    assert ("https://example.com" in text) is not remove_urls
    assert [heading.level for heading in headings] == [1, 2, 1]
    assert [heading.char_position for heading in headings] == [
        text.index("1 "),
        text.rindex("2 Second"),
        text.index("3 Last"),
    ]
    for heading in headings:
        assert text.startswith(heading.title, heading.char_position)
    cover, first, second, last = build_vibeflow_pieces(text, headings)
    assert cover.text.startswith("Preface")
    assert first.text.index("before") < first.text.index("| 2 Second |") < first.text.index("after")
    assert first.text.endswith("after")
    assert second.text.startswith("middle") and second.text.endswith("middle")
    assert last.text == "last body"


@pytest.mark.parametrize("damage", ["not_zip", "missing_parts", "invalid_xml"])
def test_malformed_docx_raises_value_error(tmp_path: Path, damage: str) -> None:
    """DOCX package and XML failures use the extraction failure contract."""
    path = tmp_path / "broken.docx"
    if damage == "not_zip":
        path.write_bytes(b"not a zip")
    else:
        with ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", b"<document/>")
            if damage == "invalid_xml":
                archive.writestr("[Content_Types].xml", b"<Types>")
    with pytest.raises(ValueError, match="DOCX"):
        extract_docx_headings(str(path))
